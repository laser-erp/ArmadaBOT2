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


FNS_FIELDS = {'kpp': 'КПП', 'ogrn': 'ОГРН', 'legalAddress': 'юр. адрес'}


def enrich(inn):
    """Дозаполнить карточку заказчика из ФНС (та же функция, что «Загрузить» в АРМАДЕ): наименование, ОГРН, КПП,
    юр. адрес. «руками не вносить все данные» (Евгений 14.12). → список того, что подтянули (для сообщения в чат)."""
    if not inn:
        return []
    try:
        from utils import bank_store, fns_lookup
        c = bank_store.client(inn)
        req = c.get('req', {}) or {}
        need_name = not c.get('name')
        need = {k: v for k, v in FNS_FIELDS.items() if not req.get(k)}
        if not need_name and not need:
            return []
        p = fns_lookup.lookup(inn)
        if not p:
            return []
        got, upd = [], {}
        if need_name and p.get('name'):
            upd['name'] = p['name']; got.append('наименование')
        new_req = {}
        for k in need:
            val = p.get('address') if k == 'legalAddress' else p.get(k)
            if val:
                new_req[k] = val; got.append(FNS_FIELDS[k])
        if new_req:
            upd['req'] = {**req, **new_req}
        if not upd:
            return []
        bank_store.save_client(inn, **upd)
        if upd.get('name'):
            try:
                names = bank_store.load('names'); names[str(upd['name']).lower()] = str(inn); bank_store.save('names', names)
            except Exception:
                pass
        return got
    except Exception:
        import logging
        logging.exception('ФНС: не дозаполнили карточку %s', inn)
        return []
