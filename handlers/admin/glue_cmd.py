"""/glue — привязать заявки последних дней без заказа к уже начатым/закрытым заказам (utils/zayavka_glue).
Евгений 1.12: заявка «Ракеты» пришла после начала заказа №17 — заказчик и ставка в таблице пустые."""
import datetime

from aiogram import Dispatcher
from aiogram.types import Message

import config


async def glue_cmd(message: Message):
    done = await glue_all(message.bot)
    await message.answer('\n\n'.join(done) if done else 'Заявок без заказа, которые можно привязать, не нашёл.')


async def glue_all(bot):
    """Заявки последних 3 дней без заказа → к заказам. → тексты «🔗 Привязал…». Сам, без /glue (1.12: «Рассчитать
    заказ» №17 спросил заказчика — заявка «Ракеты» ещё не была приклеена)."""
    from utils import zayavka_queue as zq
    from utils.zayavka_glue import glue, _day
    today = datetime.date.today()
    done, seen = [], set()
    for zid, meta in reversed(zq._all()):
        f = meta.get('fields', {})
        day = _day(f.get('date') if isinstance(f.get('date'), str) else '')
        key = (f.get('load'), f.get('date'))
        if meta.get('track_id') or meta.get('cancelled') or not day or (today - day).days > 3 or key in seen:
            continue
        seen.add(key)  # одна заявка, присланная несколько раз, — один раз
        text = await glue(bot, zid, meta)
        if text:
            done.append(text)
    return done


async def contacts_cmd(message: Message):
    """/kontakty — контакты загрузки/выгрузки всех заказов с заявкой — в лист «Контакты» (кого там ещё нет)."""
    from gs.contacts import save
    from utils import zayavka_queue as zq
    from utils.busy import busy, run
    tids = sorted({int(m['track_id']) for _, m in zq._all() if str(m.get('track_id') or '').isdigit()})
    n = 0
    async with busy(message, 'Записываю контакты…'):
        for tid in tids:
            n += await run(save, tid)
    await message.answer(f'📇 В лист «Контакты» записал {n} контакт(ов) из {len(tids)} заказов с заявкой.')


async def learn_cmd(message: Message):
    """/obuchenie — рассчитанные заказы с заявкой → образцы для нейросети (самообучение, utils/learn_examples)."""
    from utils import zayavka_queue as zq, learn_examples
    from utils.busy import busy, run
    tids = sorted({int(m['track_id']) for _, m in zq._all() if str(m.get('track_id') or '').isdigit() and zq.full(m)})
    done, wrong = 0, []
    async with busy(message, 'Сверяю заявки с рассчитанными заказами…'):
        for tid in tids:
            try:
                ex = await run(learn_examples.check, tid)
            except Exception:
                continue
            if ex:
                done += 1
                if ex['diff']:
                    wrong.append(f'№{tid}: ' + ', '.join(ex['diff']))
    await message.answer(f'🧠 Образцов заявок: {done} из {len(tids)} заказов с заявкой.'
                         + ('\nПрочитал не так (записал в «Бот: журнал»): ' + '; '.join(wrong) if wrong else ''))


def register_glue_cmd(dp: Dispatcher):
    dp.register_message_handler(learn_cmd, lambda m: m.from_user.id in config.admin, commands=['obuchenie'], state='*')
    dp.register_message_handler(contacts_cmd, lambda m: m.from_user.id in config.admin, commands=['kontakty'], state='*')
    dp.register_message_handler(glue_cmd, lambda m: m.from_user.id in config.admin, commands=['glue'], state='*')
