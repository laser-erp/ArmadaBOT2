"""«📦 Заказы»: заявки на будущие рейсы (Евгений 1.12: «а где мой заказ на завтра?»).
Номер заказа появляется, когда водитель начинает рейс, — до этого заказ виден в списке как заявка: дата, заказчик, водитель."""
import datetime

from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from utils import zayavka_queue as zq
from utils import zayavka_store as store


def ahead(now=None):
    """Отправленные/в очереди заявки без заказа, рейс сегодня или позже → [(zid, meta)] по дате."""
    now = now or datetime.datetime.now()
    out = []
    for zid, m in zq._all():
        if m.get('replaced_by') or m.get('done') or m.get('track_id') or not (m.get('sent') or m.get('queued')):
            continue
        day = zq.load_at(m.get('fields', {}), now)[0]
        if day and day < now.date():
            continue
        out.append((zid, m))
    return sorted(out, key=lambda x: zq._order(x, now))


TITLE = '📦 Заказы'  # Евгений 2.12 выбрал: без пояснений
BACK = '🔙 Назад'
_SHEET = {'at': 0, 'names': {}}


def sheet_names():
    """Номер заказа (столбец Z) → заказчик (F) из «Основной таблицы» — для старых заказов без заявки в боте.
    Одно чтение на 5 минут."""
    import time
    if time.time() - _SHEET['at'] < 300:
        return _SHEET['names']
    try:
        from gs.gs import _book
        from gs.sheets import main as sheet_main
        ws = sheet_main(_book())
        z, f, d = ws.col_values(26), ws.col_values(6), ws.col_values(4)
        _SHEET['names'] = {str(n).strip(): (f[i] if i < len(f) else '') for i, n in enumerate(z) if str(n).strip()}
        _SHEET['cars'] = {str(n).strip(): (d[i] if i < len(d) else '').strip() for i, n in enumerate(z) if str(n).strip()}
        _SHEET['at'] = time.time()
    except Exception:
        pass
    return _SHEET['names']


def sheet_cars():
    """Номер заказа (Z) → госномер (D) — для фильтра «по машине»."""
    sheet_names()
    return _SHEET.get('cars', {})


async def edit_or_answer(message, text, markup, edit):
    """Кнопки списка заказов меняют то же сообщение (назад — к тому же списку); команда — новое сообщение."""
    if edit:
        try:
            await message.edit_text(text, reply_markup=markup)
            return
        except Exception:
            pass
    await message.answer(text, reply_markup=markup)


def _dt(day, when):
    return datetime.datetime.combine(day, when or datetime.time(0)) if day else datetime.datetime.min


def zv_at(meta, now=None):
    """Время загрузки по заявке (для порядка в списке)."""
    return _dt(*zq.load_at(meta.get('fields', {}), now or datetime.datetime.now()))


def track_at(track, meta=None, now=None):
    """Время загрузки заказа: день — дата заказа в боте (она точнее даты, прочитанной из заявки),
    время — из заявки, иначе время начала рейса."""
    now = now or datetime.datetime.now()
    day = zq.load_at({'date': track.time or ''}, now)[0]
    when = zq.load_at((meta or {}).get('fields', {}), now)[1] if meta else None
    if not when:
        when = zq.load_at({'date': (track.time_start or '')[:10], 'time': (track.time_start or '')[10:]}, now)[1]
    if not day:
        return zv_at(meta or {}, now)
    return _dt(day, when)


def label(meta):
    f = meta.get('fields', {})
    at = zv_at(meta)  # как у заказов: «02.12 11:00», без года
    when = at.strftime('%d.%m') if at.year > 1 else zq.when(meta)  # Евгений 2.12: в строке без времени
    return f'🗓 {when} · {(zq.customer_name(f) or f.get("load") or "заявка")[:26]}'


async def card(query: CallbackQuery):
    from handlers.admin.zayavka import summary
    zid = query.data[len('oz_'):]
    meta = store.load(zid)
    if not meta:
        await query.message.answer('Заявку не нашёл.')
        return
    state = 'в очереди у водителя' if meta.get('queued') and not meta.get('sent') else \
        ('принята водителем' if meta.get('accepted_at') else 'отправлена водителю')
    head = (f'🗓 Заказ на {zq.when(meta)} — {state} ({meta.get("rider_name") or "водитель не выбран"}).\n'
            'Номер заказа появится, когда водитель начнёт рейс; тогда же — документы, счёт и письмо.\n\n')
    m = InlineKeyboardMarkup(row_width=1)
    m.add(InlineKeyboardButton('✏️ Дописать водителю', callback_data=f'zvm_{zid}'))
    m.add(InlineKeyboardButton(BACK, callback_data='orders_back'))
    await edit_or_answer(query.message, head + summary(meta), m, True)
