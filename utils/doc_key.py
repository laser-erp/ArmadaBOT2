"""Ключ документа (счёт/акт) по заявке и по заказу (Евгений 9.12: «если нажму выставить счёт, а он уже выставлен — бот скажет?»).
Документы лежат под ключом заявки (zid) или заказа ('t<номер>'); раньше экран «Документы» смотрел только на тот ключ, через который его
открыли, и по заказу, где счёт выставлен «с другой стороны», предлагал выставить второй. find() — под каким ключом по этому заказу уже
есть документ (заявка, заказ, общий счёт); нет — тот же ключ."""


def _order(key):
    if key.startswith('t') and key[1:].isdigit():
        return key[1:]
    from utils import zayavka_store as store
    return str((store.load(key) or {}).get('track_id') or '')


def find(key):
    key = str(key)
    from utils import bank_store
    docs = bank_store.load('docs')
    if docs.get(key, {}).get('bill') or docs.get(key, {}).get('act'):
        return key  # быстрый путь: документ уже под этим ключом
    tid = _order(key)
    keys = [key]
    if tid:
        from utils import zayavka_queue as zq
        zid, _ = zq.for_track(tid)
        keys += [k for k in (f't{tid}', zid) if k and k != key]
    have = [k for k in keys if docs.get(k, {}).get('bill') or docs.get(k, {}).get('act')]
    if have:
        return next((k for k in have if docs[k].get('bill')), have[0])
    for k, d in docs.items():  # заказ вошёл в общий счёт (group)
        if d.get('bill') and set(keys) & set(d.get('group') or ()):
            return k
    return key
