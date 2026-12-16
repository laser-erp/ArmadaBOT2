"""Путевой лист: PDF с повтором и кнопкой «прислать ещё раз» (11.12: MAX не ответил вовремя — лист не дошёл,
а бот молчал). Текст «что вписать» приходит всегда; если файл не ушёл — кнопка пришлёт его из архива
files/waybills/<номер>.pdf."""
import logging
import os

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from utils import doc_send

RETRY = 'Не ушёл. Нажмите «📄 Прислать путевой лист» — пришлю из архива.'


def _btn(no, text='📄 Прислать путевой лист'):
    return InlineKeyboardMarkup().add(InlineKeyboardButton(text=text, callback_data=f'wb_{no}'))


def _path(no):
    return os.path.join('files', 'waybills', f'{no}.pdf')


def _say(no):
    try:  # размер и наличие — чтобы не звать повторно, если файла нет
        return os.path.getsize(_path(no)) > 0
    except OSError:
        return False


async def for_shift(message, uid, name):
    """PDF при открытии смены (кнопка — на случай, если не дошёл)."""
    try:
        from handlers.admin.shift_cancel import BTN  # 7.12: «Открыть смену» нажали случайно
        from utils import bank_store
        from utils.waybill import make
        car = (bank_store.load('last_car') or {}).get(str(uid)) or 'М277НО198'
        no, pdf = make(car, name, uid=uid)
        kb = InlineKeyboardMarkup().row(InlineKeyboardButton(text='📄 Прислать ещё раз', callback_data=f'wb_{no}')).add(BTN)
        ok = await doc_send.send_document(message.bot, message.chat.id, pdf, f'Путевой лист {no}.pdf',
                                          f'🧾 Путевой лист № {no} ({car}) — распечатать, с ним к медику и на выпуск.', kb)
        if not ok:
            await message.answer(f'Путевой лист № {no} ' + RETRY + ' Ниже — тот же лист.', reply_markup=_btn(no))
    except Exception:
        logging.exception('Путевой лист')


async def existing(message, uid):
    """16.12 (аудит): повторная кнопка «Открыть смену» — показать уже выписанный лист смены, новый номер не брать."""
    try:
        from utils.waybill import day
        got = day(uid)
        if not got:
            return False
        no, pdf = got
        try:  # чтобы кнопка «Прислать путевой лист» нашла файл в архиве
            os.makedirs(os.path.join('files', 'waybills'), exist_ok=True)
            with open(_path(no), 'wb') as f:
                f.write(pdf)
        except OSError:
            pass
        ok = await doc_send.send_document(message.bot, message.chat.id, pdf, f'Путевой лист {no}.pdf',
                                          f'🧾 Путевой лист № {no} — уже выписан при открытии смены.')
        if not ok:
            await message.answer(f'Путевой лист № {no} ' + RETRY, reply_markup=_btn(no))
        return ok
    except Exception:
        logging.exception('Путевой лист: показать открытый')
        return False


async def close(message, mileage):
    """Закрытие смены: текст «что вписать» с кнопкой, затем PDF с повтором."""
    try:
        from utils.waybill import close as wb_close
        got = wb_close(message.from_user.id, mileage)
        if not got:
            return
        no, pdf, text = got
        await message.answer(text, reply_markup=_btn(no))
        ok = await doc_send.send_document(message.bot, message.chat.id, pdf, f'Путевой лист {no} — закрыт.pdf')
        if not ok:
            await message.answer(RETRY, reply_markup=_btn(no))
    except Exception:
        logging.exception('Путевой лист: закрытие')


async def again(query: CallbackQuery):
    """Кнопка «Прислать путевой лист» — повторить отправку из архива."""
    no = (query.data or '').split('_')[-1]
    if not _say(no):
        await query.message.answer(f'Путевой лист № {no} не нашёл в архиве.')
        return
    with open(_path(no), 'rb') as f:
        data = f.read()
    ok = await doc_send.send_document(query.bot, query.message.chat.id, data, f'Путевой лист {no}.pdf')
    await query.message.answer('Путевой лист выше.' if ok else 'Опять не ушёл — попробуйте через минуту.',
                               reply_markup=None if ok else _btn(no))


def register_waybill(dp: Dispatcher):
    dp.register_callback_query_handler(again, lambda c: (c.data or '').startswith('wb_'), state='*')
