"""HTTP-запросы к MAX Bot API (dev.max.ru/docs-api). Токен — files/max.json (кладётся командой /max_token), не в git."""
import json
import os
import ssl

import aiohttp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, 'files', 'max.json')
BASE = 'https://platform-api2.max.ru'
LIMIT = 4000  # длина текста сообщения в MAX


class MaxError(Exception):
    pass


def load():
    try:
        with open(PATH, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(**kw):
    data = {**load(), **kw}
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
    return data


def token():
    return load().get('token', '')


def _ssl():
    from maxbot.ca_certs import ROOT_CA, SUB_CA
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(cadata=ROOT_CA + '\n' + SUB_CA)
    return ctx


_sessions = {}


async def session(kind='send'):
    """2.12 (Евгений: «очень долго грузит» в MAX; в журнале — отправка висела до 90 с): приём событий (долгий опрос)
    и отправка — разные соединения; отправка без повторного использования соединений, ждём не дольше 20 с."""
    s = _sessions.get(kind)
    if s is None or s.closed:
        poll = kind == 'poll'
        s = aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=_ssl(), force_close=not poll),
                                  timeout=aiohttp.ClientTimeout(total={'poll': 90, 'upload': 120}.get(kind, 45), connect=30))
        # 2.12: из Казахстана подключение к MAX порой > 10 с («Connection timeout», нажатия по 11–71 с) — ждём до 30 с
        _sessions[kind] = s
    return s


async def call(method, path, params=None, body=None, tok=None):
    import asyncio
    kind = 'poll' if path == '/updates' else 'send'
    for attempt in (1, 2):  # сбой связи или зависание — ещё раз, новым соединением
        try:
            return await _call(kind, method, path, params, body, tok)
        except aiohttp.ClientConnectorError:  # не подключились — письмо точно не ушло, пробуем ещё раз
            if attempt == 2 or kind == 'poll':
                raise
        except (asyncio.TimeoutError, aiohttp.ClientConnectionError):
            # 7.12 (Евгений, скрины: «Укажите стоимость» дважды, одометр «не принят»): MAX ответил поздно, но сообщение
            # часто уже доставлено — повтор давал дубль, а ошибка обрывала шаг (бот не ждал одометр). Отправку не
            # повторяем и шаг не обрываем; чтение — повторяем.
            if kind == 'poll' or attempt == 2:
                raise
            if method != 'GET':
                # 7.12 (Евгений, скрин 14:48: «Введите показания одометра» не пришло, бот ждёт ответ): MAX не ответил,
                # а сообщение НЕ дошло — молча считать отправленным нельзя. Исключение: send() сам проверит, дошло ли.
                raise MaybeSent(f'{method} {path}: нет ответа от MAX')


class MaybeSent(Exception):
    """Запрос на изменение ушёл, а ответа нет: мог дойти, мог нет — решает вызывающий (send проверяет по истории чата)."""


async def _call(kind, method, path, params, body, tok):
    s = await session(kind)
    params = {k: v for k, v in (params or {}).items() if v is not None}
    async with s.request(method, BASE + path, params=params, json=body,
                         headers={'Authorization': tok or token()}) as r:
        text = await r.text()
        try:
            data = json.loads(text) if text else {}
        except ValueError:
            data = {'raw': text[:300]}
        if r.status >= 400:
            raise MaxError(f'{r.status} {data.get("code", "")} {data.get("message", data)}')
        return data


async def updates(marker=None, timeout=30):
    return await call('GET', '/updates', {'marker': marker, 'timeout': timeout, 'limit': 100})


async def send(user_id=None, chat_id=None, text='', attachments=(), fmt=None):
    body = {'text': text[:LIMIT]}
    if attachments:
        body['attachments'] = list(attachments)
    if fmt:
        body['format'] = fmt
    # 8.12 (Евгений, скрин: под «Бот обновлён» — карточка ATI.SU): превью ссылок в MAX не строим
    params = {'user_id': user_id, 'chat_id': chat_id, 'disable_link_preview': 'true'}
    try:
        return await call('POST', '/messages', params, body)
    except MaybeSent:
        # 7.12: нет ответа — смотрим историю чата: такое сообщение бота уже есть за последние 2 минуты — дошло (повтор дал бы
        # дубль), нет — шлём ещё раз (иначе потерянный вопрос — бот ждёт ответ, которого человек не ждёт)
        import logging
        if await delivered(user_id, chat_id, body['text']):
            logging.getLogger('max').warning('MAX: сообщение дошло, ответ запоздал')
            return {}
        logging.getLogger('max').warning('MAX: сообщение не дошло — отправляю ещё раз')
        return await call('POST', '/messages', params, body)


def _chat_of(user_id):
    try:
        from maxbot import store
        for rec in store._db()['users'].values():
            if int(rec.get('max_user') or 0) == int(user_id) and rec.get('chat_id'):
                return rec['chat_id']
    except Exception:
        pass
    return None


async def delivered(user_id, chat_id, text, now=None):
    """Есть ли в чате наше сообщение с таким текстом за последние 2 минуты (чтение истории; ошибка = «неизвестно» → нет)."""
    import time
    chat = chat_id or _chat_of(user_id)
    if not chat:
        return False
    try:
        got = await call('GET', '/messages', {'chat_id': chat, 'count': 6})
    except Exception:
        return False
    now = (now or time.time()) * 1000
    want = ' '.join(str(text or '')[:LIMIT].split())
    for m in got.get('messages') or ():
        body = m.get('body') or {}
        if (m.get('sender') or {}).get('is_bot') and now - (m.get('timestamp') or 0) < 120_000 \
                and ' '.join(str(body.get('text') or '').split()) == want:
            return True
    return False


async def edit(mid, text=None, attachments=None, fmt=None):
    body = {}
    if text is not None:
        body['text'] = text[:LIMIT]
    if attachments is not None:
        body['attachments'] = list(attachments)
    if fmt:
        body['format'] = fmt
    return await call('PUT', '/messages', {'message_id': mid}, body)


async def get_message(mid):
    return await call('GET', f'/messages/{mid}')


async def delete(mid):
    return await call('DELETE', '/messages', {'message_id': mid})


async def answer(callback_id, notification=None):
    if not notification:  # в Telegram ответ без текста только гасит «часики»; в MAX их нет
        return {}
    return await call('POST', '/answers', {'callback_id': callback_id}, {'notification': notification})


async def pin(chat_id, mid):
    """2.12: закрепить (документация — для групп и каналов; для личного чата пробуем, ошибка — в журнал)."""
    return await call('PUT', f'/chats/{chat_id}/pin', body={'message_id': mid, 'notify': False})


async def unpin(chat_id):
    return await call('DELETE', f'/chats/{chat_id}/pin')


async def action(chat_id, what='typing_on'):
    return await call('POST', f'/chats/{chat_id}/actions', body={'action': what})


async def upload(data, name, kind='file'):
    """Файл → токен для вложения {'type': kind, 'payload': {'token': …}}. kind: file | image."""
    up = await call('POST', '/uploads', {'type': kind})
    form = aiohttp.FormData(quote_fields=False)
    form.add_field('data', data, filename=name)
    s = await session('upload')
    async with s.post(up['url'], data=form) as r:
        got = json.loads(await r.text() or '{}')
    if kind == 'image':
        photos = got.get('photos') or {}
        return next(iter(photos.values()), {}).get('token') or up.get('token')
    return got.get('token') or up.get('token')


async def download(url):
    s = await session('upload')
    async with s.get(url) as r:
        if r.status >= 400:
            raise MaxError(f'файл: {r.status}')
        return await r.read()


async def set_commands(cmds):
    """Подсказки при вводе «/» в MAX: [(команда, описание)] (до 32)."""
    return await call('PATCH', '/me/commands', body={'commands': [{'name': n, 'description': d[:128]} for n, d in cmds[:32]]})


async def me(tok=None):
    return await call('GET', '/me', tok=tok)
