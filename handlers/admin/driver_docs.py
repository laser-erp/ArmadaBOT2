"""/voditel — ВУ и СНИЛС водителя для путевого листа (приказ Минтранса № 390, п. 6: серия, номер, дата выдачи ВУ и СНИЛС).
Админ присылает одной строкой «Наволоцкий Е.Н.; 78 12 345678 от 01.02.2020; 123-456-789 00» — бот сохраняет на сервере
(bank_store 'driver_docs', в git не попадает) и удаляет сообщение из чата. ФИО — как в боте (имя водителя)."""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message

import config
from utils import bank_store

ASK = ('🪪 Для путевого листа пришлите одной строкой через «;»:\nФИО как в боте; ВУ серия номер от дата; СНИЛС\n'
       'Например: Наволоцкий Е.Н.; 78 12 345678 от 01.02.2020; 123-456-789 00\nСообщение я удалю из чата.')


def parse(text):
    parts = [p.strip() for p in (text or '').split(';')]
    if len(parts) != 3 or not all(parts):
        return None
    return parts[0], {'vu': parts[1], 'snils': parts[2]}


async def start(message: Message, state: FSMContext):
    await state.set_state('drv_docs')
    await message.answer(ASK)


async def got(message: Message, state: FSMContext):
    got = parse(message.text)
    try:
        await message.delete()
    except Exception:
        pass
    if not got:
        await message.answer('Не разобрал — нужно три части через «;». ' + ASK.split('\n', 1)[1])
        return
    await state.finish()
    data = bank_store.load('driver_docs') or {}
    data[got[0]] = got[1]
    bank_store.save('driver_docs', data)
    await message.answer(f'🪪 Сохранил для {got[0]}: ВУ и СНИЛС пойдут в путевой лист.')


def register_driver_docs(dp: Dispatcher):
    admin = lambda m: m.from_user.id in config.admin  # noqa: E731
    dp.register_message_handler(start, admin, commands=['voditel'], state='*')
    dp.register_message_handler(got, admin, state='drv_docs')
