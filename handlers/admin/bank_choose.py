"""📧 Отправить заказчику → что отправить (Евгений 9.12): три отдельные кнопки «🧾 Счёт», «📄 Акт», «📎 Документы водителя» — по одной
или вместе, и «☑️ Всё сразу». Нажатое бот понимает и следующим сообщением пишет «Выбрано: …» с кнопкой «✅ Отправить на <адрес>».
Письмо — одно, со всем выбранным (handlers/admin/bank_mail._send_mail; выбор — тот же bkm_sel, что у «☑️ Что отправить»)."""
import logging

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from utils import bank_bill_view, bank_store
from utils.busy import run


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def groups(doc, driver, mine):
    """→ {'b': ('Счёт', [ids]), 'a': (...), 'd': ('Документы водителя', [пути]), 'm': ('Ваши сканы', [пути])}; пустые — не нужны."""
    n = doc.get('bill_no', '')
    out = {}
    if doc.get('bill'):
        out['b'] = (f'Счёт №{n}', ['bill'])
    if doc.get('act'):
        out['a'] = (f'Акт №{n}', ['act'])
    if driver:
        out['d'] = ('Документы водителя', list(driver))
    if mine:
        out['m'] = ('Ваши сканы', list(mine))
    return out


def _on(g, sel):
    return bool(g[1]) and all(i in sel for i in g[1])


def keyboard(key, gr, sel):
    m = InlineKeyboardMarkup(row_width=2)
    icon = {'b': '🧾', 'a': '📄', 'd': '📎', 'm': '📎'}
    row = []
    for w, g in gr.items():
        n = f' ({len(g[1])})' if w in 'dm' else ''
        row.append(_btn(('✅ ' if _on(g, sel) else '⬜ ') + f'{icon[w]} {g[0]}{n}', f'bkq_{w}_{key}'))
    for i in range(0, len(row), 2):
        m.row(*row[i:i + 2])
    allids = [i for g in gr.values() for i in g[1]]
    m.add(_btn(('✅ ' if allids and all(i in sel for i in allids) else '⬜ ') + '☑️ Всё сразу', f'bkq_x_{key}'))
    m.add(_btn('📎 Приложить свои ТрН / сканы', f'bkms_{key}'))
    return m


def chosen_text(gr, sel):
    parts = [g[0] if w not in 'dm' else f'{g[0]} ({len(g[1])} {_files(len(g[1]))})' for w, g in gr.items() if _on(g, sel)]
    return 'Выбрано: ' + ', '.join(parts) if parts else 'Пока ничего не выбрано — нажмите кнопки выше.'


def _files(n):
    return 'файл' if n % 10 == 1 and n % 100 != 11 else ('файла' if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else 'файлов')


def send_markup(key, doc, has_sel):
    from utils import mailer
    from handlers.admin.bank_mail import address_for
    m = InlineKeyboardMarkup(row_width=1)
    address = address_for(key, doc)
    if has_sel:
        if address:
            m.add(_btn(f'✅ Отправить на {address}', f'bkmto_c_{key}'))
        m.add(_btn('✏️ На другой адрес', f'bkmto_o_{key}'))
        if mailer.enabled():
            m.add(_btn(f'📨 Себе на проверку ({mailer.settings()[1] or "себе"})', f'bkmto_m_{key}'))
        m.add(_btn('📲 Файлы сюда — переслать в WhatsApp/Telegram', f'bkmto_t_{key}'))
        try:
            from handlers.admin.doc_share import buttons as share  # 7.12: заказчику в Telegram/MAX
            m.add(share('bk', key)[1])
        except Exception:
            logging.exception('Кнопка «заказчику в мессенджер»')
    return m


async def _state(state, key):
    from handlers.admin.bank_sel import driver_files
    data = await state.get_data()
    doc = await run(bank_bill_view.doc_for, key)
    return doc, groups(doc, driver_files(doc), data.get('bkm_scans', {}).get(key, [])), data


async def screen(message, key, state):
    """Экран выбора: ничего не выбрано; выбирает админ."""
    from utils.doc_key import find
    key = find(key)
    await state.update_data(bk_key=key, bkm_sel={**((await state.get_data()).get('bkm_sel') or {}), key: []})
    doc, gr, _ = await _state(state, key)
    # 16.12 (Евгений: «а почему снова это? я же уже сформировал счета»): это НЕ пересоздание счёта/акта —
    # здесь выбираем, что вложить в письмо заказчику (отправка), либо отмечаем «уже отправил сам».
    already = ''
    try:
        from utils import bank_store as _bs
        _d = (_bs.load('docs') or {}).get(key, {})
        if _d.get('docs_sent') or _d.get('docs_got'):
            def _when(v):
                v = str(v or '').strip()
                return '' if not v else ('не нужны (ЭДО/наличные)' if v == 'не требуется' else v)
            already = '\n✅ Документы уже отмечены: ' + ', '.join(
                x for x in (f'отправлены {_when(_d.get("docs_sent"))}' if _d.get('docs_sent') else '',
                            f'получены {_when(_d.get("docs_got"))}' if _d.get('docs_got') else '') if x) \
                + '. Переслать письмом ещё раз?'
    except Exception:
        already = ''
    head = (f'📤 Отправить письмом {doc.get("name", "заказчику")}? Счёт и акт уже сформированы — '
            'выберите, что вложить в письмо (по одному или всё сразу).' + already)
    if 'd' not in gr:
        head += '\nФайлов от водителя по этому заказу нет.'
    kb = keyboard(key, gr, [])
    kb.row(_btn('📨 Отправил по ЭДО', f'bke_{key}'),  # 17.12: дата отправки — из вопроса
           _btn('✅ Уже отправил сам — отметить дату', f'bkp_k_{key}'))  # 16.12: без отправки ботом
    await message.answer(head, reply_markup=kb)


async def press(query: CallbackQuery, state: FSMContext):
    w, key = query.data[len('bkq_'):].split('_', 1)
    doc, gr, data = await _state(state, key)
    sel = set((data.get('bkm_sel') or {}).get(key) or [])
    ids = [i for g in gr.values() for i in g[1]]
    if w == 'x':
        sel = set() if ids and all(i in sel for i in ids) else set(ids)
    elif w in gr:
        sel = (sel - set(gr[w][1])) if _on(gr[w], sel) else (sel | set(gr[w][1]))
    store = {**(data.get('bkm_sel') or {}), key: [i for i in ids if i in sel]}
    await state.update_data(bkm_sel=store)
    try:
        await query.message.edit_reply_markup(reply_markup=keyboard(key, gr, sel))
    except Exception:
        pass
    old = (data.get('bkm_st') or {}).get(key)  # прежнее «Выбрано: …» — убрать, новое — ниже
    if old:
        try:
            await query.message.bot.delete_message(query.message.chat.id, old)
        except Exception:
            pass
    st = await query.message.answer(chosen_text(gr, sel), reply_markup=send_markup(key, doc, bool(sel)))
    await state.update_data(bkm_st={**(data.get('bkm_st') or {}), key: getattr(st, 'message_id', None)})
    try:
        await query.answer()
    except Exception:
        pass


def register_bank_choose(dp: Dispatcher):
    dp.register_callback_query_handler(press, lambda c: c.data.startswith('bkq_'), state='*')
