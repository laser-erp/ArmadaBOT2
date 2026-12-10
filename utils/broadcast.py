"""Сообщение водителям при выкладке (Евгений 19.11: «когда бот обновляется, нужно об этом писать»).

Запуск на сервере: venv/bin/python -m utils.broadcast before|after
1.12 (Евгений: «после обновления водителя возвращать к тому же шагу — как было перед обновлением»):
after — каждому водителю его шаг: ждал ответа — «ответьте на последний вопрос выше» (шаг сохранён, utils/fsm_store);
был между шагами — кнопки ровно его шага (как в меню до обновления). Админам, которые не водители, — ничего
(им итог из self_update.sh); админу-водителю — только after с его шагом (без «обновляется»).
"""
import asyncio
import json
import sys

import requests

import config
from utils.db_connection import create_session_factory
from utils.db_query import get_all_rider

BEFORE = '⏳ Бот обновляется — это около 1 минуты. Пожалуйста, пока ничего не нажимайте.'
WAITING = '✅ Бот обновлён, всё на месте. Продолжайте с того же шага — ответьте на последний вопрос выше.'
# 7.12 (Евгений: «почему он об этом не пишет? Как я должен узнать?») — какой именно вопрос ждёт ответа
ASK = {'wait_mileage_order': 'одометр на погрузке', 'wait_mileage': 'одометр (ЕТО)', 'wait_close_shift': 'конечный пробег',
       'wait_odometr': 'одометр на выгрузке', 'wait_gas': 'остаток топлива', 'wait_customer': 'заказчика',
       'wait_shift_price': 'цену литра топлива', 'wait_shift_liters': 'сколько литров заправили',
       'wait_liters': 'сколько литров заправили', 'wait_fuel_fact': 'сколько топлива в баке', 'wait_source': 'откуда заказчик',
       'wait_price_oil': 'цену литра топлива', 'wait_refuel_full': 'про заправку', 'wait_document': 'фото документов'}


def waiting_text(state):
    what = ASK.get(str(state).split(':')[-1])
    return (f'✅ Бот обновился. Он ждёт от вас {what} — пришлите, пожалуйста (если уже отправляли во время обновления — '
            'ещё раз).') if what else WAITING
MENU = '✅ Бот обновлён, всё на месте. Продолжайте:'


async def _plan(kind):
    """[(chat_id, текст, кнопки|None)]."""
    factory = create_session_factory(config.DATABASE_URL)
    riders = await get_all_rider(factory)
    admins = {int(a) for a in config.admin}
    ids = sorted({int(r.user_id) for r in riders})
    if kind == 'before':
        return [(u, BEFORE, None) for u in ids if u not in admins]
    from utils import fsm_store
    from utils.service import choose_menu
    saved = fsm_store.load()
    out = []
    for u in ids:
        if fsm_store.state_of(saved, u):
            out.append((u, waiting_text(fsm_store.state_of(saved, u)), None))
            continue
        try:
            async with factory() as db:
                markup = await choose_menu(u, db)
            out.append((u, MENU, json.dumps(markup.to_python(), ensure_ascii=False)))
        except Exception as e:
            print('меню не собрали', u, type(e).__name__)
            out.append((u, MENU.replace(' Продолжайте:', ' Нажмите /start.'), None))
    return out


def _to_max(chat, text, markup):
    """7.12: человек сейчас в MAX — туда (раньше «Бот обновлён…» уходило только в Telegram, Евгений его не видел)."""
    try:
        from maxbot import api, store, outgoing
        t = store.target(chat) if api.token() else None
        if not t:
            return None
        kb = outgoing.attachment(markup) if markup else None

        async def go():
            try:
                return await api.send(t['max_user'], None, text, [kb] if kb else [])
            finally:
                for x in list(api._sessions.values()):
                    await x.close()
        return ('max', outgoing._mid(asyncio.run(go())))
    except Exception as e:
        print('MAX не ответил', chat, type(e).__name__)
        return None


def main(kind):
    from utils import ephemeral  # 7.12: «обновлено» — не навсегда: без кнопок — через 5–10 мин, меню — заменяется следующим
    for chat, text, markup in asyncio.run(_plan(kind)):
        ttl = ephemeral.SHORT if kind == 'before' else (ephemeral.KEEP_MENU if markup else ephemeral.MEDIUM)
        group = 'menu' if markup else None
        sent = _to_max(chat, text, markup)
        if sent:
            ephemeral.add(chat, sent[0], sent[1], ttl, group)
            continue
        try:
            r = requests.post(f'https://api.telegram.org/bot{config.bot_api}/sendMessage',
                              data={'chat_id': chat, 'text': text, **({'reply_markup': markup} if markup else {})},
                              timeout=10)
            ephemeral.add(chat, 'tg', (r.json().get('result') or {}).get('message_id'), ttl, group)
        except Exception as e:  # не мешаем выкладке
            print('не отправили', chat, type(e).__name__)
    print('разослано:', kind)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'before')
