"""Дозаполнение карточки заказчика (11.12: Евгений — «адреса e-mail то есть, пусть составит инфу»).
В карточках у части заказчиков название записано как «Общество с ограниченной ответственностью» без имени —
подставляем то, что бот уже знает: из заявок (название заказчика), из писем (имя в заголовке отправителя)
и из адресов. Пишем только в пустые/формальные поля, ничего не затираем."""
import re

from utils import bank_store
from utils.firm import clean, short_firm

GENERIC = ('ООО', 'ИП', 'АО', 'ПАО', 'ЗАО', 'ОАО', 'ОДО', 'АНО')
BAD = re.compile(r'(?i)\bперевозчик\b|\bзаказчик\b|\bинн\b|\bкпп\b|\bогрн\b|\bтел\b|[|/*]')


def _ok(name):
    """Название годится в карточку: не обрывок заявки и не длиннее 80 знаков."""
    s = clean(name)
    return s if s and len(s) <= 80 and not BAD.search(s) else ''


def _blank(name):
    s = (name or '').strip()
    return not s or short_firm(s) in GENERIC


def name_for(address):
    """Название фирмы для адреса: из писем (заголовок «От») или из названий заявок."""
    a = str(address or '').lower()
    if not a:
        return ''
    try:
        for r in reversed(list((bank_store.load('mail_replies') or {}).values())):
            frm = clean(r.get('from') or '')
            if a not in frm.lower():
                continue
            m = re.match(r'^([^<]+)<', frm)
            name = (m.group(1) if m else frm.split('@')[0]).strip(' "')
            if name and '@' not in name:
                return name
    except Exception:
        pass
    return ''


def fill(inn, name='', email=''):
    """Дописать в карточку заказчика название/почту, если там пусто или только «ООО»/«ИП»."""
    inn = str(inn or '').strip()
    if not inn:
        return {}
    data = bank_store.load('clients') or {}
    card = data.get(inn) or {}
    changed = {}
    good = _ok(name)
    if good and _blank(card.get('name')):
        changed['name'] = good
    if email and not card.get('email'):
        changed['email'] = clean(email)
    if changed:
        card = {**card, **changed}
        data[inn] = card
        bank_store.save('clients', data)
        try:  # эта ветка пишет clients.json напрямую — досылаем контрагента в АРМАДУ
            from utils import armada_sync
            armada_sync.push_client_bg(inn)
        except Exception:
            pass
    return changed
