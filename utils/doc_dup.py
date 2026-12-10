"""Защита от дубля счёта (Евгений 9.12: «важен сейф от дублирования счетов одному заказчику с теми же суммами и маршрутами в одну дату»).
Перед выставлением ищем уже выставленный документ: тот же заказчик (ИНН), та же сумма, та же дата погрузки и тот же маршрут — под ЛЮБЫМ
ключом (заявка / заказ). Документы самого заказа (достроить акт к счёту) дублем не считаются."""
import re


def _norm(route):
    return re.sub(r'[^0-9a-zа-яё]+', '', str(route or '').lower())[:60]


def _route_of(key):
    """Маршрут уже выставленного документа — из его заявки (без обращения к таблице)."""
    try:
        from utils import zayavka_queue as zq, zayavka_store as store
        if key.startswith('t') and key[1:].isdigit():
            meta = zq.for_track(key[1:])[1] or {}
        else:
            meta = store.load(key) or {}
        return zq.route(meta.get('fields') or {})
    except Exception:
        return ''


def similar(key, info, kind):
    """→ [(ключ, запись документа)] уже выставленных на то же: заказчик + сумма + дата погрузки + маршрут."""
    from utils import bank_store
    from utils.doc_key import find
    if not info.get('inn') or not info.get('amount'):
        return []
    docs = bank_store.load('docs')
    own = {key, find(key)}
    out = []
    for k, d in docs.items():
        if k in own or d.get('group_of'):
            continue
        has = {'bill': d.get('bill'), 'act': d.get('act')}
        if not (has['bill'] if kind == 'bill' else has['act'] if kind == 'act' else (has['bill'] or has['act'])):
            continue
        if d.get('inn') != info['inn'] or abs(float(d.get('amount') or 0) - float(info['amount'] or 0)) > 0.5:
            continue
        if not d.get('load_date') or str(d['load_date']) != str(info.get('load_date') or ''):
            continue
        r_old, r_new = _norm(_route_of(k)), _norm(info.get('route'))
        if r_old and r_new and r_old[:25] != r_new[:25]:
            continue  # маршруты известны и разные — другой рейс
        out.append((k, d))
    return out


def text(dups, info):
    k, d = dups[0]
    what = ' и '.join(x for x in (f'счёт №{d.get("bill_no", "")}' if d.get('bill') else '', 'акт' if d.get('act') else '') if x)
    order = f' (заказ №{d["track_id"]})' if d.get('track_id') else ''
    return (f'⚠️ Похоже на дубль: по {d.get("name") or info.get("customer") or "этому заказчику"} уже выставлен {what}{order} — '
            f'{float(d.get("amount") or 0):,.0f} ₽'.replace(',', ' ') + f', погрузка {d.get("load_date")}'
            + (f', маршрут: {info["route"]}' if info.get('route') else '') + '.\nВыставить ещё один такой же?')
