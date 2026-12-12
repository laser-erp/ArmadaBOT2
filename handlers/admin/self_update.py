"""🔄 Обновить бота (Евгений 25.11: свой выкладчик, не зависит от минут GitHub Actions).

Показывает, что нового на GitHub (строки deploy/ЗАПУСК.md), по «✅ Выложить» запускает deploy/self_update.sh
отдельным процессом (бот перезапустится; итог придёт сообщением). Кнопку нажимает Евгений — это его «ок».
"""
import logging
import os
import subprocess

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

import config
from utils.busy import run

SRC = '/root/armada-bot-src'
KEY = '/root/.ssh/armada_deploy'
ENV = dict(os.environ, GIT_SSH_COMMAND=f'ssh -i {KEY} -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new')


def _git(*args):
    return subprocess.run(['git', '-C', SRC, *args], env=ENV, capture_output=True, text=True, timeout=60)


def news():
    """(есть ли новое, текст)."""
    if not os.path.isdir(SRC):
        return False, 'Выкладчик не установлен на сервере — сообщите Claude.'
    f = _git('fetch', '-q', 'origin', 'main')
    if f.returncode:
        return False, 'Не достучался до GitHub — попробуйте через пару минут.'
    diff = _git('diff', 'HEAD', 'origin/main', '--', 'deploy/ЗАПУСК.md').stdout
    rows = [r[1:].split('|') for r in diff.splitlines() if r.startswith('+|')]
    rows = [f'• {c[2].strip()}' for c in rows if len(c) > 3]
    count = _git('rev-list', '--count', 'HEAD..origin/main').stdout.strip()
    if count in ('', '0'):
        return False, '✅ Новых обновлений нет — у бота последняя версия.'
    return True, 'Есть обновление:\n' + ('\n'.join(rows[-8:]) if rows else f'(изменений: {count})')


async def menu(query: CallbackQuery):
    if query.from_user.id not in config.admin:
        return
    ok, text = await run(news)
    markup = None
    if ok:
        markup = InlineKeyboardMarkup(row_width=2).add(
            InlineKeyboardButton(text='✅ Выложить', callback_data='upd_go'),
            InlineKeyboardButton(text='Отмена', callback_data='upd_no'))
    await query.message.answer(text, reply_markup=markup)


def _via(query):
    try:
        from maxbot import store
        return 'MAX' if store.target(query.message.chat.id) else 'Telegram'
    except Exception:
        return 'Telegram'


def done_text():
    """8.12 (Евгений: «пусть пишет: уже установлено через MAX / через Telegram»): кто и когда уже обновил."""
    from utils import bot_settings
    d = bot_settings.load().get('upd_done') or {}
    return f'✅ Это обновление уже установлено через {d["via"]} ({d["at"]}).' if d.get('via') else \
        '✅ Это обновление уже установлено.'


async def go(query: CallbackQuery):
    if query.from_user.id not in config.admin:
        return
    ok, _ = await run(news)
    if not ok:  # кнопка осталась в другом мессенджере, а обновление уже поставили
        try:
            await query.message.edit_text(done_text(), reply_markup=None)
        except Exception:
            await query.message.edit_reply_markup(reply_markup=None)
            await query.message.answer(done_text())
        return
    try:
        import datetime
        from zoneinfo import ZoneInfo
        from utils import bot_settings
        bot_settings.save(upd_done={'via': _via(query), 'at': datetime.datetime.now(ZoneInfo('Europe/Moscow')).strftime('%d.%m %H:%M')})
    except Exception:
        pass
    await query.message.edit_reply_markup(reply_markup=None)
    subprocess.Popen(['setsid', '-f', 'bash', f'{SRC}/deploy/self_update.sh'], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    m = await query.message.answer('⏳ Обновляю. Бот перезапустится примерно через минуту, итог пришлю сообщением.')
    try:  # 7.12: исчезает через 5 минут
        from maxbot import store
        from utils import ephemeral
        t = store.target(query.message.chat.id)
        mid = store.mid_of(m.message_id) if t else m.message_id
        ephemeral.add(query.message.chat.id, 'max' if t else 'tg', mid, ephemeral.SHORT, group='upd_wait')
    except Exception:
        pass


async def cancel(query: CallbackQuery):
    await query.message.edit_reply_markup(reply_markup=None)
    await query.message.answer('Обновление отложено.')


async def sync_pin(bot, force=False):
    """Евгений 1.12: «закреп должен пропадать, когда обновил, и появляться у админа, только когда есть новое».
    Есть новое → закреплённое «📌 Есть обновление: …» с «✅ Обновить» (текст обновляется, если добавилось ещё);
    нового нет → открепить и удалить. Раз в 10 минут (utils/scheduler) и при запуске бота."""
    from utils import bot_settings
    ok, text = await run(news)
    pins = bot_settings.load().get('upd_pin', {})
    pins = {k: (v if isinstance(v, dict) else {'id': v, 'text': ''}) for k, v in pins.items()}  # старый закреп — тоже снять
    for a in config.admin:
        key, cur = str(a), pins.get(str(a))
        try:
            if not ok:
                if cur:
                    try:
                        await bot.unpin_chat_message(a, cur['id'])
                    except Exception:
                        pass
                    try:
                        await bot.delete_message(a, cur['id'])
                    except Exception:
                        pass
                    pins.pop(key, None)
                continue
            body = '📌 ' + text
            m = InlineKeyboardMarkup().add(InlineKeyboardButton(text='✅ Обновить', callback_data='upd_go'))
            if cur and cur.get('text') == body and not force:
                continue
            try:  # 2.12: в MAX закрепа нет — правка старого сообщения выше по чату не видна → всегда новое внизу
                from maxbot import store as max_store
                in_max = bool(max_store.target(a))
            except Exception:
                in_max = False
            if cur and (force or in_max):  # 2.12: /pin — новое сообщение внизу чата
                try:
                    await bot.delete_message(a, cur['id'])
                except Exception:
                    pass
            elif cur:
                try:
                    await bot.edit_message_text(body, a, cur['id'], reply_markup=m)
                    pins[key] = {'id': cur['id'], 'text': body}
                    continue
                except Exception:
                    pass
            msg = await bot.send_message(a, body, reply_markup=m, disable_notification=True)
            try:  # 12.12: в MAX закрепа нет — сообщение всё равно должно остаться и запомниться
                await bot.pin_chat_message(a, msg.message_id, disable_notification=True)
            except Exception:
                logging.exception('Обновление: закрепить не вышло (сообщение отправлено)')
            pins[key] = {'id': msg.message_id, 'text': body}
        except Exception:
            logging.exception('Обновление: не смог сообщить админу %s', a)
    bot_settings.save(upd_pin=pins)


async def pin_cmd(message):
    """/pin — проверить обновления сейчас и закрепить, если есть новое."""
    await sync_pin(message.bot, force=True)
    from utils import bot_settings
    if not bot_settings.load().get('upd_pin', {}).get(str(message.from_user.id)):
        await message.answer('✅ Новых обновлений нет — закреплять нечего.')


def register_self_update(dp: Dispatcher):
    dp.register_callback_query_handler(menu, lambda c: c.data == 'upd_menu', state='*')
    dp.register_message_handler(pin_cmd, lambda m: m.from_user.id in config.admin, commands=['pin'], state='*')
    dp.register_callback_query_handler(go, lambda c: c.data == 'upd_go', state='*')
    dp.register_callback_query_handler(cancel, lambda c: c.data == 'upd_no', state='*')
