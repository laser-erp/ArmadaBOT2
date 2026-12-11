"""Оформленные письма «Почта Бизнес» {номер заказа: {id, track, batch}} (вынесено из pochta_otpravka.py 1.12 без изменений)."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


LETTERS = os.path.join(ROOT, 'files', 'pochta_letters.json')


def remember(order_num, **data):
    """Оформленные письма {номер заказа: {id, track, batch}} — чтобы перекачать конверт/повторить Ф103."""
    try:
        with open(LETTERS, encoding='utf-8') as f:
            all_ = json.load(f)
    except (OSError, ValueError):
        all_ = {}
    all_[str(order_num)] = {**all_.get(str(order_num), {}), **data}
    os.makedirs(os.path.dirname(LETTERS), exist_ok=True)
    with open(LETTERS, 'w', encoding='utf-8') as f:
        json.dump(all_, f, ensure_ascii=False)
    return all_[str(order_num)]


def letter(order_num):
    """Оформленное письмо по номеру заказа: из своего списка, иначе — поиск в «Почта Бизнес» (GET /1.0/shipment/search)."""
    try:
        with open(LETTERS, encoding='utf-8') as f:
            got = json.load(f).get(str(order_num)) or {}
    except (OSError, ValueError):
        got = {}
    from utils.pochta_otpravka import ready, _call
    if got.get('id') or got.get('track') or got.get('tids') or not ready():
        return got  # 11.12: запись без id (трек уже есть) — не теряем её из-за поиска в Почте
    try:
        found = _call('GET', '/1.0/shipment/search', params={'query': str(order_num)}).json()
        x = found[0] if found else {}
        return remember(order_num, id=x['id'], track=x.get('barcode', ''), batch=x.get('batch-name', '')) if x else {}
    except Exception:
        return {}
