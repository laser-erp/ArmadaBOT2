"""Проверка одометра (Евгений 19.11): меньше прошлого или больше на 1500+ км — переспросить.

16.11 тестовый ЕТО ночью с одометром 347 888 дал подачу −65 141 км. Теперь бот замечает такое сразу.
Если водитель уверен — отправляет то же число ещё раз, и бот его принимает.
"""
import datetime
import json
import os

JUMP = 1500
_TODAY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'files', 'odo_today.json')


def last_odometer(tracks):
    """Последний известный одометр — из последнего заказа водителя (по номеру)."""
    for t in sorted(tracks, key=lambda t: t.id, reverse=True):
        v = str(t.mileage or '').strip()
        if v.isdigit():
            return int(v)
    return None


def car_last(car):
    """30.11 (Евгений: «бот не привязывает вопрос об одометре к номеру машины»): прошлый одометр ЭТОЙ машины —
    последнее ЕТО по госномеру в листе «ЕТО» (а не последний заказ водителя: вчера он мог ехать на другой)."""
    try:
        from gs.gs import find_eto
        v = str(find_eto(car) or '').replace(' ', '').replace('\xa0', '')
        return int(v) if v.isdigit() else None
    except Exception:
        return None


def remember(user_id, car, value):
    """Сегодняшнее ЕТО водителя: на какой машине и с каким одометром — для заказов и закрытия смены."""
    try:
        data = json.load(open(_TODAY, encoding='utf-8'))
    except (OSError, ValueError):
        data = {}
    data[str(user_id)] = {'date': datetime.date.today().isoformat(), 'car': car, 'odo': int(value)}
    os.makedirs(os.path.dirname(_TODAY), exist_ok=True)
    json.dump(data, open(_TODAY, 'w', encoding='utf-8'), ensure_ascii=False)


def today_prev(user_id, tracks):
    """Для заказа/закрытия смены: прошлый одометр — сегодняшнего ЕТО и сегодняшних заказов этой машины.
    ЕТО сегодня не было — как раньше, по последнему заказу водителя."""
    try:
        rec = json.load(open(_TODAY, encoding='utf-8')).get(str(user_id))
    except (OSError, ValueError):
        rec = None
    if not rec or rec.get('date') != datetime.date.today().isoformat():
        return last_odometer(tracks)
    today = datetime.date.today().strftime('%d.%m.%Y')
    vals = [int(str(t.mileage).strip()) for t in tracks if t.time == today and str(t.mileage or '').strip().isdigit()]
    return max(vals + [rec['odo']])


async def checked(message, state, prev):
    """→ int, если одометр в порядке или подтверждён повтором; иначе None (бот уже переспросил)."""
    text = (message.text or '').strip().replace(' ', '')
    if not text.isdigit():
        await message.answer('Напишите показания одометра цифрами, например 283500')
        return None
    value = int(text)
    async with state.proxy() as data:
        if prev is None or prev <= value <= prev + JUMP or data.get('odo_confirm') == value:
            data.pop('odo_confirm', None)
            return value
        data['odo_confirm'] = value
    why = 'меньше прошлого' if value < prev else f'на {value - prev} км больше прошлого'
    await message.answer(f'Проверьте одометр: прошлый был {prev}, вы ввели {value} — {why}.\n'
                         'Если всё верно — отправьте это же число ещё раз.')
    return None
