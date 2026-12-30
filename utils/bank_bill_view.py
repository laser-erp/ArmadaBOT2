"""Вид счёта/акта по заказу с учётом Армады (правило 35): что выставлено, оплачен ли счёт из аванса,
можно ли предлагать «отправить на почту»; doc для письма — локальный + недостающее из Армады.
Порядок (Евгений 30.12): счёт по Армаде → аванс контрагента → оплачен ли счёт из аванса → отправка."""
import logging

from utils import armada_bills, bank_store


def _info(key, info=None):
    if info is not None:
        return info
    try:
        from utils import bank_docs
        return bank_docs.gather(key) or {}
    except Exception as e:
        logging.info('счёт/акт: данные по ключу %s не собраны: %s', key, str(e)[:200])
        return {}


def state(key, doc=None, info=None):
    """→ (локальный doc, состояние Армады). Счёт/акт/аванс — по Армаде; локальный docs — кэш/фолбэк."""
    doc = bank_store.load('docs').get(key, {}) if doc is None else doc
    info = _info(key, info)
    client = {'name': info.get('customer') or '', 'inn': info.get('inn') or ''}
    st = armada_bills.for_track(info.get('track_id'), advance=True, client=client) if info.get('track_id') else None
    return doc, st


def menu_state(key, info=None):
    """doc из docs.json + состояние Армады (для меню и «уже выставлено»)."""
    return state(key, None, info)


def for_display(key, doc=None, info=None):
    """Состояние Армады для меню/кнопки (без локального doc)."""
    return state(key, doc, info)[1]


def has_bill(doc, st):
    return bool((doc or {}).get('bill') or armada_bills.bill(st))


def has_act(doc, st):
    return bool((doc or {}).get('act') or armada_bills.act(st))


def bill_no(doc, st):
    b = armada_bills.bill(st) or {}
    return str((doc or {}).get('bill_no') or b.get('tochkaBillNumber') or b.get('number') or '')


def email_ready(doc, st):
    """«📧 Отправить заказчику на почту»: счёт (или акт) есть — оплата из аванса не блокирует отправку
    (Евгений 30.12: «если не оплачен — всё равно можно/нужно предложить отправить на почту»)."""
    return has_bill(doc, st) or has_act(doc, st)


def done_text(doc, st):
    """«✅ Счёт №… выставлен / ✅ Акт создан / 💳 Оплачен из аванса» — с учётом Армады."""
    doc = doc or {}
    out = ''
    if has_bill(doc, st):
        n = bill_no(doc, st)
        out += f'\n✅ Счёт №{n} выставлен' if n else '\n✅ Счёт выставлен'
    if has_act(doc, st):
        out += '\n✅ Акт создан'
    if has_bill(doc, st) and armada_bills.paid_from_advance(st):
        out += '\n💳 Оплачен из аванса'
    return out


def already_text(doc, st):
    """Ответ на повторное «выставить»: что уже есть (локально или в Армаде)."""
    what = []
    if has_bill(doc, st):
        n = bill_no(doc, st)
        what.append(f'счёт №{n}' if n else 'счёт')
    if has_act(doc, st):
        what.append('акт')
    return f'ℹ️ По этому заказу уже выставлено: {" и ".join(what)}. Второй не создаю.'


def doc_for(key, doc=None, info=None):
    """doc для письма/выбора вложений: локальный + недостающие счёт/акт/номер/имя/ИНН/трек из Армады.
    Локально уже есть счёт и акт — возвращает как есть (Армаду не спрашивает)."""
    d = dict(bank_store.load('docs').get(key, {}) if doc is None else (doc or {}))
    if d.get('bill') and d.get('act'):
        return d
    info = _info(key, info)
    _, st = state(key, d, info)
    inv = armada_bills.bill(st) or armada_bills.act(st) or {}
    if not d.get('bill') and armada_bills.bill(st):
        d['bill'] = str(inv.get('tochkaBillId') or '')
        d['bill_no'] = str(inv.get('tochkaBillNumber') or inv.get('number') or '')
    if not d.get('act') and armada_bills.act(st):
        d['act'] = str(inv.get('tochkaActId') or '')
        d['bill_no'] = d.get('bill_no') or str(inv.get('tochkaBillNumber') or inv.get('number') or '')
    for k, v in (('name', info.get('customer')), ('inn', info.get('inn')), ('track_id', info.get('track_id')),
                 ('amount', info.get('amount'))):
        if not d.get(k) and v:
            d[k] = v
    return d
