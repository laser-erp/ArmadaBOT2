"""Сообщения об обновлении живут недолго (Евгений 7.12: «они занимают много места — пусть показываются какое-то время,
а потом исчезают»). Тот, кто отправил (бот, broadcast, say), записывает сюда чат и номер сообщения; бот раз в минуту
удаляет просроченные. group — «заменяемое»: новое сообщение группы убирает прежнее (меню после обновления — одно).
Файл files/ephemeral.json. Платформа 'tg' — номер сообщения Telegram, 'max' — mid MAX."""
import json
import os
import time

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'files', 'ephemeral.json')
SHORT, MEDIUM, NEWS, KEEP_MENU = 300, 600, 1800, 86400


def _load():
    try:
        with open(PATH, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _save(items):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(items, f, ensure_ascii=False)
    os.replace(PATH + '.tmp', PATH)


def add(chat, platform, mid, ttl, group=None):
    if not mid:
        return
    now = time.time()
    items = _load()
    if group:
        for it in items:
            if it.get('group') == group and str(it['chat']) == str(chat):
                it['due'] = now
    items.append({'chat': chat, 'p': platform, 'id': mid, 'due': now + ttl, 'group': group})
    _save(items[-500:])


def expire(group):
    """9.12 (Евгений: «плашка «Обновляю» не пропала»): бот перезапустился — сообщения группы удалить сразу."""
    items = _load()
    hit = False
    for i in items:
        if i.get('group') == group:
            i['due'] = 0
            hit = True
    if hit:
        _save(items)


def soon(chat, mid, secs=45):
    """8.12: сообщение «Думаю…» удалили своим ходом — но MAX мог не ответить; запись оставляем страховкой: удалим ещё раз через secs."""
    items = _load()
    hit = False
    for i in items:
        if str(i['chat']) == str(chat) and str(i['id']) == str(mid):
            i['due'] = min(i['due'], time.time() + secs)
            hit = True
    if hit:
        _save(items)


def retry(it, secs=120, limit=4):
    """Удалить не вышло (MAX не ответил) — попробовать позже, не больше limit раз."""
    n = int(it.get('n') or 0) + 1
    if n > limit:
        return False
    items = _load()
    items.append({**it, 'n': n, 'due': time.time() + secs})
    _save(items[-500:])
    return True


def discard(chat, mid):
    """Сообщение уже удалено своим ходом — из очереди убрать."""
    items = _load()
    left = [i for i in items if not (str(i['chat']) == str(chat) and str(i['id']) == str(mid))]
    if len(left) != len(items):
        _save(left)


def add_msg(chat, message, ttl):
    """Только что отправленное ботом сообщение (aiogram Message) — удалить через ttl, даже если бот перезапустится.
    Платформа — по тому, где человек сейчас (MAX: номер сообщения → mid MAX)."""
    try:
        from maxbot import store
        t = store.target(chat)
        mid = store.mid_of(message.message_id) if t else message.message_id
        add(chat, 'max' if t else 'tg', mid, ttl)
        return mid
    except Exception:
        return None


def take_due(now=None):
    """Просроченные → список; из файла убираются."""
    now = now or time.time()
    items = _load()
    due = [i for i in items if i['due'] <= now]
    if due:
        _save([i for i in items if i['due'] > now])
    return due


async def cleanup():
    """Удалить просроченные (вызывается ботом раз в минуту)."""
    import asyncio
    import requests
    import config
    for it in take_due():
        try:
            if it['p'] == 'max':
                from maxbot import api
                await api.delete(it['id'])
            else:
                await asyncio.to_thread(lambda: requests.post(
                    f'https://api.telegram.org/bot{config.bot_api}/deleteMessage',
                    data={'chat_id': it['chat'], 'message_id': it['id']}, timeout=10))
        except Exception:
            retry(it)  # 8.12: MAX не ответил (до 45 с на вызов) — «Думаю…» оставалось навсегда; пробуем ещё до 4 раз


async def loop():
    import asyncio
    while True:
        await asyncio.sleep(60)
        try:
            await cleanup()
        except Exception:
            pass
