"""Реквизиты заказчика из заявки — сразу в карточку (bank_store → лист «Заказчики»).
Евгений 30.11: «из заявки бот вытащил реквизиты для оплаты?» — раньше брал их из текста только при выставлении счёта
и не сохранял; почтовый адрес для оригиналов не брал вовсе. Сохранённое раньше (админ мог поправить) не затираем."""
import logging


def remember(text, fields):
    """→ что записали {…} (пусто — нечего/уже было)."""
    inn = (fields or {}).get('inn')
    if not inn or not text:
        return {}
    try:
        from utils import bank_store, requisites
        req, extra = requisites.parse(text, inn), requisites.contacts(text)
        old = bank_store.client(inn)
        merged = {**req, **{k: v for k, v in old.get('req', {}).items() if v}}
        changes = {'req': merged} if merged != old.get('req', {}) else {}
        changes.update(requisites.merge_contacts(old, extra))  # 10.12: склейку адреса заменяем чистым
        if changes:
            bank_store.save_client(inn, **changes)
        return changes
    except Exception:
        logging.exception('Реквизиты из заявки: не записали')
        return {}


def from_zayavki(inn):
    """1.12 (Евгений: «посмотри существующие заявки, чтобы лишний раз не просить адрес, который есть в заявке»):
    почтового адреса в карточке нет — ищем его во всех сохранённых заявках этого заказчика; нашли — в карточку."""
    try:
        from utils import bank_store, requisites, zayavka_queue as zq
        cur = bank_store.client(inn).get('post_address', '') if inn else ''
        if cur and not requisites.glued(cur):  # 10.12: склейку («… Фактический адрес: …») адресом не считаем
            return cur
        for _, meta in reversed(zq._all()):
            if (meta.get('fields') or {}).get('inn') == inn:
                addr = requisites.contacts(meta.get('text') or '').get('post_address')
                if addr:
                    name = {} if bank_store.client(inn).get('name') else {'name': zq.customer_name(meta.get('fields') or {})}
                    bank_store.save_client(inn, post_address=addr, **{k: v for k, v in name.items() if v})
                    return addr
    except Exception:
        logging.exception('Почтовый адрес из старых заявок')
    return ''


def lack_list(inn, customer=''):
    """Чего не хватает о заказчике: [«р/с и БИК», «юр. адрес», …] (с ИНН; без ИНН — пусто)."""
    if not inn:
        return []
    try:
        from utils import bank_store, requisites
        c = bank_store.client(inn)
    except Exception:
        return []
    kind = 'ip' if len(str(inn)) == 12 or str(customer).upper().startswith('ИП') else 'company'
    lack = requisites.missing(c.get('req', {}), kind)
    if not c.get('post_address') and not from_zayavki(inn):
        lack.append('почтовый адрес для оригиналов')
    if not c.get('email'):
        lack.append('почта для документов')
    return lack


def lack_line(inn, customer=''):
    """Строка в карточку заявки: чего не хватает о заказчике для счёта, акта и отправки оригиналов (Евгений 30.11:
    «не во всех заявках есть реквизиты — бот должен понимать, что у него не хватает таких-то данных»)."""
    if not inn:
        return '⚠️ Заказчик без ИНН — для счёта пришлите карточку предприятия (или ✏️ Заказчик).'
    lack = lack_list(inn, customer)
    if not lack:
        return '🏦 Реквизиты заказчика: всё есть (счёт, акт, оригиналы).'
    return '⚠️ О заказчике не хватает: ' + ', '.join(lack) + ' — перешлите мне его карточку предприятия (или ✉️ Запросить реквизиты).'
