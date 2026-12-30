"""☑️ Что отправить заказчику (Евгений 8.12: «я хочу регулировать, что отправить!»). В письме со счётом по умолчанию
всё выбрано: счёт, акт, фото ТрН водителя и ваши сканы. На экране «Куда отправить» — «☑️ Что отправить»: галочки на каждый
файл; выбор действует на письмо заказчику, «себе на проверку» и пересылку файлов в чат."""
import os

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from utils import bank_bill_view, bank_store
from utils.busy import run


def driver_files(doc):
    """Фото/сканы документов, которые водитель приложил при закрытии заказа (files/<заказ>/) — идут в письмо сами
    (Евгений 8.12: «но водитель их уже приложил!»)."""
    import os
    tid = str((doc or {}).get('track_id') or '')
    folder = os.path.join('files', tid)
    return [os.path.join(folder, f) for f in sorted(os.listdir(folder))
            if os.path.isfile(os.path.join(folder, f))] if tid.isdigit() and os.path.isdir(folder) else []


def items(doc, driver, mine):
    """→ [(id, подпись)]: счёт, акт, затем файлы водителя и ваши (id файла — его путь)."""
    n = doc.get('bill_no', '')
    out = []
    if doc.get('bill'):
        out.append(('bill', f'Счёт №{n}'))
    if doc.get('act'):
        out.append(('act', f'Акт №{n}'))
    out += [(p, f'ТрН водителя: {os.path.basename(p)}') for p in driver]
    out += [(p, f'Ваш скан: {os.path.basename(p)}') for p in mine]
    return out


def chosen(data, key, all_ids):
    """Выбранные id (нет выбора — всё); пустой список — ничего не выбрано."""
    sel = (data.get('bkm_sel') or {}).get(key)
    return list(all_ids) if sel is None else [i for i in all_ids if i in sel]


async def _all(state, key):
    data = await state.get_data()
    doc = await run(bank_bill_view.doc_for, key)
    return doc, items(doc, driver_files(doc), data.get('bkm_scans', {}).get(key, [])), data


async def show(message, state, key, edit=False):
    doc, its, data = await _all(state, key)
    sel = chosen(data, key, [i for i, _ in its])
    m = InlineKeyboardMarkup(row_width=1)
    for n, (i, label) in enumerate(its):
        m.add(InlineKeyboardButton(text=('✅ ' if i in sel else '⬜ ') + label, callback_data=f'bksl_{n}_{key}'))
    m.add(InlineKeyboardButton(text='➡️ Готово — куда отправить', callback_data=f'bksd_{key}'))
    text = f'☑️ Что отправить {doc.get("name", "")}? Нажимайте на файл, чтобы убрать или вернуть.\nВыбрано: {len(sel)} из {len(its)}.'
    if edit:
        await message.edit_text(text, reply_markup=m)
    else:
        await message.answer(text, reply_markup=m)


async def ask(query: CallbackQuery, state: FSMContext):
    await show(query.message, state, query.data[len('bksel_'):])


async def toggle(query: CallbackQuery, state: FSMContext):
    n, key = query.data[len('bksl_'):].split('_', 1)
    doc, its, data = await _all(state, key)
    ids = [i for i, _ in its]
    if int(n) >= len(ids):
        return
    sel = set(chosen(data, key, ids))
    sel ^= {ids[int(n)]}
    store = data.get('bkm_sel') or {}
    store[key] = list(sel)
    await state.update_data(bkm_sel=store)
    await show(query.message, state, key, edit=True)


async def done(query: CallbackQuery, state: FSMContext):
    from handlers.admin.bank_mail import mail
    await query.message.delete()
    query.data = 'bkm_' + query.data[len('bksd_'):]
    await mail(query, state)


def register_bank_sel(dp: Dispatcher):
    dp.register_callback_query_handler(ask, lambda c: c.data.startswith('bksel_'), state='*')
    dp.register_callback_query_handler(toggle, lambda c: c.data.startswith('bksl_'), state='*')
    dp.register_callback_query_handler(done, lambda c: c.data.startswith('bksd_'), state='*')
