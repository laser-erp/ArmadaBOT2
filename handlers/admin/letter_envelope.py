"""Конверт, который ещё у вас (Евгений 7.12: «если есть ещё не отправленные, но уже оформленные письма — предлагать
объединить отправления в один конверт»): при оформлении письма на новый заказ — «📎 Положить в конверт с №83» вместо
второго письма; после оформления — «✅ Сдал в отделение» (дальше в этот конверт класть не предлагаем)."""
import logging

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardButton

from utils.busy import run


def _b(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


async def opened_for(tid, inn):
    """→ (открытый конверт заказчика или None, запись счёта этого заказа)."""
    try:
        from utils import bank_docs, bank_store
        from utils.open_letter import open_for
        doc = bank_store.load('docs').get(bank_docs.key_for(track_id=tid), {})
        if doc.get('bill') and not doc.get('docs_sent'):
            return await run(open_for, doc.get('inn') or inn), doc
        return None, doc
    except Exception:
        logging.exception('Письмо: открытый конверт заказчика')
        return None, {}


def add_button(opened, doc):
    return _b(f'📎 Положить в конверт с №{opened["bill_no"]} (оформлен {opened["sent"][8:10]}.{opened["sent"][5:7]}, ещё у вас)',
              f'plad_{doc["bill_no"]}_{opened["bill_no"]}')


def note(opened):
    return (f'\n\n📎 Конверт с №{opened["bill_no"]} (трек {opened["track"] or "—"}) оформлен {opened["sent"][8:10]}.'
            f'{opened["sent"][5:7]} и, судя по всему, ещё у вас — документы можно положить в него, второе письмо не нужно.')


def handed_button(tids):
    return _b('✅ Сдал в отделение', 'plh_' + '-'.join(tids))


async def add_btn(query: CallbackQuery):
    """«📎 Положить в конверт»: отправка и трек — как у того письма (utils/sent_sync.attach)."""
    from utils.sent_sync import attach
    _, bill, with_bill = query.data.split('_')
    await query.message.edit_reply_markup(reply_markup=None)
    text = await run(attach, bill, with_bill)
    await query.message.answer(('✅ ' + text + '\nРаспечатайте документы и положите в тот же конверт.') if text
                               else 'Не нашёл счёт или письмо — оформите письмо как обычно.')


async def handed_btn(query: CallbackQuery):
    from utils.open_letter import mark_handed
    await run(mark_handed, query.data[len('plh_'):].split('-'))
    await query.message.edit_reply_markup(reply_markup=None)
    await query.message.answer('✅ Отметил: конверт сдан в отделение.')


def register_envelope(dp: Dispatcher, admin):
    dp.register_callback_query_handler(add_btn, lambda c: admin(c) and c.data.startswith('plad_'), state='*')
    dp.register_callback_query_handler(handed_btn, lambda c: admin(c) and c.data.startswith('plh_'), state='*')
