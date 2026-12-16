"""Один бот на два мессенджера. RoutingBot — тот же aiogram Bot: если человек сейчас в MAX, ответ уходит в MAX,
иначе — в Telegram, как раньше. poll() — приём событий MAX и передача их тем же обработчикам (dp.process_update)."""
import asyncio
import io
import logging
import os
import re

from aiogram import Bot, Dispatcher, types

from maxbot import api, store, incoming, outgoing

log = logging.getLogger('max')
LINK_HINT = ('Если вы уже работаете с ботом в Telegram — наберите там /max и пришлите сюда код из 6 цифр: '
             'смены, заказы и права будут те же. Без Telegram — просто пользуйтесь ботом здесь.')


class RoutingBot(Bot):
    async def request(self, method, data=None, files=None, **kwargs):
        data = data or {}
        m = method.lower()
        if m == 'answercallbackquery' and str(data.get('callback_query_id', '')).startswith('max:'):
            return await outgoing.answer_callback(data)
        if m == 'getfile' and str(data.get('file_id', '')).startswith('max'):
            fid = data['file_id']
            name = os.path.basename((store._db()['files'].get(fid) or {}).get('name') or 'file')
            return {'file_id': fid, 'file_unique_id': fid, 'file_path': f'{fid}/{name}'}
        if 'reply_markup' in data:  # 8.12: цвет кнопок (проба) — style для Telegram, intent для MAX (maxbot/keyboards)
            from utils import btn_style
            data['reply_markup'] = btn_style.apply(data['reply_markup'])
        from utils import msg_delete  # 16.12: «🗑 Убрать» у каждого сообщения — и в Telegram, и в MAX
        data = msg_delete.add(m, data)
        t = store.target(data.get('chat_id')) if 'chat_id' in data else None
        from maxbot.both import mirror  # 7.12 (Евгений: «всё во всех мессенджерах должно быть одинаково»)
        files = await mirror(self, super().request, method, data, files, t, kwargs)
        if t and api.token():
            return await outgoing.handle(method, data, files, t, self._tg_file)
        try:
            return await super().request(method, data, files, **kwargs)
        except Exception as e:  # 8.12: Telegram не принял style кнопок — один раз без цвета, чтобы экран не пропал
            if 'reply_markup' in data and '"style"' in str(data['reply_markup']):
                import logging
                logging.warning('Цвет кнопок не принят Telegram (%s) — шлю без цвета', str(e)[:120])
                from utils import btn_style
                data['reply_markup'] = btn_style.strip(data['reply_markup'])
                return await super().request(method, data, files, **kwargs)
            raise

    async def _tg_file(self, file_id):
        """Файл Telegram по file_id (переслать в MAX) → (bytes, имя)."""
        f = await self.get_file(file_id)
        buf = await super().download_file(f.file_path)
        return buf.getvalue(), os.path.basename(f.file_path or 'file')

    async def download_file(self, file_path, destination=None, timeout=None, chunk_size=65536, seek=True,
                            destination_dir=None, make_dirs=True, **kw):
        if not str(file_path).startswith('max'):
            args = {k: v for k, v in dict(destination=destination, chunk_size=chunk_size, seek=seek,
                                         destination_dir=destination_dir, make_dirs=make_dirs).items()}
            if timeout is not None:
                args['timeout'] = timeout
            return await super().download_file(file_path, **args)
        raw = await api.download(store.file_url(str(file_path).split('/')[0]))
        if destination_dir:
            destination = os.path.join(destination_dir, file_path)
        if destination is None:
            destination = io.BytesIO()
        if isinstance(destination, (str, os.PathLike)):
            if make_dirs and os.path.dirname(str(destination)):
                os.makedirs(os.path.dirname(str(destination)), exist_ok=True)
            with open(destination, 'wb') as f:
                f.write(raw)
            return destination
        destination.write(raw)
        if seek:
            destination.seek(0)
        return destination


async def _linked(max_user, chat_id, text):
    """6 цифр → привязка к номеру Telegram. Привязанный тоже может перепривязаться новым кодом
    (Евгений 1.12: привязал MAX ко второму аккаунту, а заказы водителя — на первом)."""
    if not re.fullmatch(r'\s*\d{6}\s*', text or ''):
        return False
    if str(max_user) in store._db()['links'] and text.strip() not in store._db()['codes']:
        return False  # у привязанного 6 цифр — просто текст (например, сумма), если это не код
    tg = store.link(max_user, text)
    msg = ('✅ Готово: в MAX вы работаете под своей учётной записью из Telegram. Наберите /start.' if tg
           else 'Код не подошёл или устарел — наберите /max в Telegram ещё раз.')
    if tg:
        store.seen(max_user, chat_id)
    await api.send(max_user, None, msg, [outgoing.MENU])  # 16.12: с «🗑 Убрать» и «☰ Меню»
    return True


# 7.12: короткие подписи — в MAX длинные обрезаются («Режим води…», «Личный каби…»)
SHORT = {'admin': '🛡 Админ-панель', 'driver': '🚛 Водитель', 'start': '🏠 Главная', 'help': 'ℹ️ Инструкция',
         'cabinet': '👤 Кабинет', 'support': '📞 Связь с админом', 'expense': '💸 Расход'}


def _is_admin(vid):
    try:
        import config
        return int(vid) in [int(x) for x in config.admin]
    except Exception:
        return True


async def _menu(upd):
    """«☰ Меню» → экран с крупными кнопками по две в ряд (Евгений 7.12: «делай новое меню»); нажатие = команда
    (/start, /cabinet…). Админу — ещё «Админ-панель» и «Режим водителя»."""
    import importlib
    mc = importlib.import_module('handlers.user.menu_commands')
    u = (upd.get('callback') or {}).get('user') or {}
    vid = store.uid(u.get('user_id'))
    cmds = list(getattr(mc, 'ADMIN_MENU', None) or getattr(mc, 'ADMIN_COMMANDS', ())) if _is_admin(vid) else list(getattr(mc, 'COMMANDS', None) or mc.ADMIN_COMMANDS)
    btns = [{'type': 'callback', 'text': SHORT.get(c.command) or c.description, 'payload': 'maxcmd_' + c.command} for c in cmds]
    rows = [btns[i:i + 2] for i in range(0, len(btns), 2)]
    try:  # 2.12: есть необновлённое — «🔄 Обновить бота» прямо в меню (в MAX закрепа нет)
        from utils import bot_settings
        if (bot_settings.load().get('upd_pin') or {}).get(str(vid)):
            rows.insert(0, [{'type': 'callback', 'text': '🔄 Обновить бота (есть новое)', 'payload': 'upd_go'}])
    except Exception:
        pass
    rows.append([{'type': 'callback', 'text': '🗑 Убрать', 'payload': 'delmsg'},  # 16.12: убрать меню
                 {'type': 'callback', 'text': '🔙 Назад', 'payload': 'menu_close'}])  # 3.12: закрыть меню
    await api.send(u.get('user_id'), None, 'Меню:', [{'type': 'inline_keyboard', 'payload': {'buttons': rows}}])


async def one(dp, upd):
    kind = upd.get('update_type')
    payload = (upd.get('callback') or {}).get('payload') or ''
    if kind == 'message_callback' and payload == 'max_menu':
        await _menu(upd)
        return
    if kind == 'message_callback' and payload.startswith('maxcmd_'):  # пункт меню → как будто набрали команду
        cb = upd['callback']
        upd = {'update_type': 'message_created', 'message': {
            'sender': cb.get('user') or {}, 'recipient': (upd.get('message') or {}).get('recipient') or {'chat_type': 'dialog'},
            'body': {'mid': '', 'text': '/' + payload[len('maxcmd_'):]}}}
        kind = 'message_created'
    if kind == 'message_created':
        m = upd.get('message') or {}
        if await _linked((m.get('sender') or {}).get('user_id'), (m.get('recipient') or {}).get('chat_id'),
                         (m.get('body') or {}).get('text')):
            return
    if kind == 'bot_started':
        u = (upd.get('user') or {}).get('user_id')
        if str(u) not in store._db()['links'] and not str(upd.get('payload') or '').startswith('c_'):  # 7.12: заказчик
            await api.send(u, None, LINK_HINT, [outgoing.MENU])
    tg, vid, _ = incoming.convert(upd)
    if tg:
        Bot.set_current(dp.bot)
        Dispatcher.set_current(dp)  # 3.12: без этого middleware zv_tag падал на каждом нажатии в MAX («не подписывается»)
        u = ((upd.get('message') or {}).get('sender') or upd.get('user') or {}).get('user_id')
        before = outgoing.ANSWERED.get(u, 0)
        st = dp.current_state(chat=vid, user=vid)
        was = await st.get_state()
        from maxbot import backlog  # 7.12: зашёл в MAX — досылаем то, что пришло, пока его здесь не было
        if backlog.pending(vid, 'max'):
            asyncio.create_task(backlog.flush(dp.bot, vid, 'max'))
        await dp.process_update(types.Update.to_object(tg))
        now = await st.get_state()  # 7.12: шаг до/после — видно в журнале, куда ушёл ввод (одометр «не принят»)
        log.info('MAX: %s %s | шаг %s → %s', kind, (payload or (upd.get('message') or {}).get('body', {}).get('text') or '')[:20],
                 was, now)
        if 'message' in tg and outgoing.ANSWERED.get(u, 0) == before:  # бот промолчал (в Telegram тоже) — подскажем меню
            await api.send(u, None, 'Выберите, что сделать:', [outgoing.MENU])


async def _commands():
    """Меню команд, как в Telegram у админа (/admin, /driver …) — в MAX одно меню на всех; чужим /admin не откроется."""
    try:
        from handlers.user.menu_commands import ADMIN_COMMANDS
        await api.set_commands([(c.command, c.description) for c in ADMIN_COMMANDS])
    except Exception as e:
        log.warning('MAX: меню команд: %s', e)


async def _safe(dp, upd):
    import time
    t0 = time.monotonic()
    try:
        await one(dp, upd)
    except Exception:
        log.exception('MAX: событие %s', upd.get('update_type'))
        try:  # 8.12 («бот завис»): человек не должен гадать — коротко говорим, что не вышло
            who = ((upd.get('callback') or {}).get('user') or (upd.get('message') or {}).get('sender') or {}).get('user_id')
            if who and upd.get('update_type') in ('message_callback', 'message_created'):
                await api.send(who, None, '⚠️ Не получилось выполнить. Нажмите «☰ Меню» и повторите — если снова так, напишите Евгению.',
                               [outgoing.MENU])
        except Exception:
            pass
    took = time.monotonic() - t0
    if took > 5:  # 2.12: «очень долго грузит» — видно в журнале, что именно долго
        log.warning('MAX: событие %s обрабатывалось %.0f с', upd.get('update_type'), took)


async def poll(dp):
    """Приём событий MAX, пока бот работает. Нет токена — ждём (его кладёт /max_token)."""
    marker, skipped = None, False
    while True:
        if not api.token():
            await asyncio.sleep(60)
            continue
        try:
            if not skipped:  # как skip_updates в Telegram: нажатия во время перезапуска не выполняем
                first = await api.updates(None, timeout=0)
                marker = first.get('marker')
                skipped = True
                from utils import missed  # 7.12: пришедшее во время обновления — «повторите, пожалуйста»
                for who, text in missed.group(missed.from_max(first.get('updates') or ())).items():
                    try:
                        await api.send(who, None, text)
                    except Exception as e:
                        log.warning('MAX: не ответили %s о пропущенном: %s', who, e)
                await _commands()
            got = await api.updates(marker)
            marker = got.get('marker', marker)
            for upd in got.get('updates') or ():
                asyncio.create_task(_safe(dp, upd))  # как в Telegram: долгий шаг одного не держит других
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning('MAX: приём событий: %s', e)
            await asyncio.sleep(15)
