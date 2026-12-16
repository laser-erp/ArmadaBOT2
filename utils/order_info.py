"""Всё, что бот знает о заказе, из всех его заявок (Евгений 1.12: «маршрут у „Ракеты“ записан неверно — только
загрузка; выгрузка Новгородская 6»). У заказа бывает несколько заявок: набросок водителю (с «Дописать в заявку») и
настоящая от заказчика, где «точный адрес и контакт дадут». Берём точное: дописанное → набросок → заявка заказчика."""
import re

KEYS = ('load', 'unload', 'load_contact', 'unload_contact')
VAGUE = r'(?i)дадут|уточн|сообщ|будет\s+позже|точный\s+адрес'


def fields_for(track_id):
    from utils import zayavka_queue as zq
    from utils.note_fields import fields_from
    metas = [m for _, m in zq._all() if str(m.get('track_id') or '') == str(track_id)]
    sources = []  # по точности: свежие «Дописать» (поздняя правка важнее), потом поля заявок
    for m in reversed(metas):  # metas отсортированы по номеру заявки (старые → новые)
        for note in reversed(m.get('extra') or []):
            sources.append(fields_from(note))
    sources += [m.get('fields') or {} for m in sorted(metas, key=lambda m: not m.get('sent'))]
    out = {}
    for k in KEYS:
        vals = [str(s.get(k) or '').strip() for s in sources if str(s.get(k) or '').strip()]
        good = next((v for v in vals if not re.search(VAGUE, v)), '')
        # 16.12 (аудит 1.9): размытое («адрес и контакт дадут») не возвращаем как адрес/контакт
        if good:
            out[k] = good
        elif k in ('load', 'unload') and vals:
            out[k] = vals[0]  # адрес: даже размытый — его обрежем ниже до «Новгородская ул.»
        else:
            out[k] = ''
    for k in ('load', 'unload'):
        if out[k] and re.search(VAGUE, out[k]):  # «Новгородская ул., точный адрес и контакт дадут»
            tail = re.split(r'(?i),?\s*(?:точный\s+адрес|адрес\s+и\s+контакт|контакт\s+дадут)', out[k])[0].strip(' ,;')
            out[k] = '' if re.search(VAGUE, tail) else tail
    full = zq.for_track(track_id)[1] or {}
    out['customer'] = zq.customer_name(full.get('fields') or {})
    out['date'] = str((full.get('fields') or {}).get('date') or '')[:10]
    return out


def route(f):
    a, b = f.get('load') or '', f.get('unload') or ''
    return f'{a} → {b}' if a and b else a or b


def sync_route(track_id):
    """В таблице маршрут без выгрузки (только загрузка) — дописать «загрузка → выгрузка». → новый маршрут или ''."""
    from gs.gs import _book, find_id
    from gs.sheets import main as sheet_main
    f = fields_for(track_id)
    if not f.get('unload'):
        return ''
    ws = sheet_main(_book())
    row = find_id(str(track_id))
    now = ws.acell(f'G{row}').value or ''
    if '→' in now or ' - ' in now:
        return ''
    new = route({'load': now or f.get('load'), 'unload': f['unload']})
    ws.update(f'G{row}', [[new]])
    return new
