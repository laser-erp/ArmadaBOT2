"""Автоподстановка в новую заявку из прошлых заявок того же заказчика
(Евгений 16.12: «предыдущий раз я прописывал контакты на выгрузке — почему они не подставлены в свежую такую же
заявку от этого же заказчика?»).
Берём из прошлых заявок того же заказчика (ИНН, иначе название):
  • контакты на загрузке/выгрузке — если адрес совпадает (по словам: «Юнтолово», «Автобусная», «Металлострой»…);
    если в новой заявке адрес пуст — берём и адрес с контактом;
  • адреса, ставку, НДС, груз — только если в новой пусто и маршрут совпадает (для адресов).
Текст «✏️ Дописать в заявку» (extra) у прошлых заявок тоже учитываем (note_fields.merge).
→ (fields, {поле: заявка-источник})."""
import os
import re

from utils import zayavka_store as store

STOP = {'ул', 'улица', 'пр', 'пркт', 'проспект', 'д', 'дом', 'к', 'корп', 'корпус', 'лит', 'литера', 'стр', 'строение',
        'г', 'город', 'пос', 'поселок', 'муниципальный', 'округ', 'на', 'в', 'и', 'по', 'обл', 'район', 'спб',
        'санкт', 'петербург', 'россия', 'обособленное', 'подразделение'}
ORG = re.compile(r'(?i)\b(ооо|оао|зао|пао|ао|ип|нко|мбоу|фгуп|гуп|муп)\b|общество\s+с\s+ограниченной\s+ответственностью|'
                 r'индивидуальный\s+предприниматель|«|»|"|\'|`')


def _tokens(s):
    s = str(s or '').lower().replace('ё', 'е')
    s = re.sub(r'[^a-zа-я0-9]+', ' ', s)
    return {w for w in s.split() if w not in STOP and (len(w) >= 3 or w.isdigit())}


def _addr_match(a, b):
    """Адреса «похожи»: ≥2 общих значимых слова (Юнтолово, Автобусная, Металлострой, 48…) или один входит в другой."""
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    if len(ta & tb) >= 2:
        return True
    na, nb = ' '.join(sorted(ta)), ' '.join(sorted(tb))
    return na in nb or nb in na


def _name(s):
    return ' '.join(ORG.sub(' ', str(s or '').lower()).replace('ё', 'е').split())


def same_customer(a, b):
    ia, ib = str((a or {}).get('inn') or '').strip(), str((b or {}).get('inn') or '').strip()
    if ia and ib:  # 16.12 (аудит 2.15): оба ИНН есть — решает ИНН; разные ИНН при похожем названии — разные заказчики
        return ia == ib
    na, nb = _name((a or {}).get('customer')), _name((b or {}).get('customer'))
    return bool(na and nb and (na == nb or na in nb or nb in na))


def _prior_fields(meta):
    f = dict(meta.get('fields') or {})
    try:
        from utils.note_fields import merge
        for note in meta.get('extra') or []:
            f, _ = merge(f, note)
    except Exception:
        pass
    return f


def prior(cur, zid=None, limit=40):
    """[(zid, fields)] — прошлые заявки того же заказчика, свежие сверху."""
    try:
        names = sorted(os.listdir(store.BASE), reverse=True)
    except OSError:
        return []
    out = []
    for z in names:
        if z == zid:
            continue
        m = store.load(z)
        if not m or m.get('cancelled'):
            continue
        f = _prior_fields(m)
        if not f or not same_customer(cur, f):
            continue
        out.append((z, f))
        if len(out) >= limit:
            break
    return out


def fill(fields, zid=None):
    """→ (новые поля, {поле: заявка-источник}). Заполняем только пустое; чужие данные не затираем."""
    cur = dict(fields or {})
    pr = prior(cur, zid)
    if not pr:
        return cur, {}
    src = {}

    def addr(f, key):
        return str(f.get(key) or '').strip()

    # 1) контакты: только при совпадении адреса (или если в новой адрес пуст — берём адрес+контакт)
    for ckey, akey in (('load_contact', 'load'), ('unload_contact', 'unload')):
        if str(cur.get(ckey) or '').strip():
            continue
        ca = addr(cur, akey)
        for z, f in pr:
            val = str(f.get(ckey) or '').strip()
            if not val:
                continue
            pa = addr(f, akey)
            if ca and pa and not _addr_match(ca, pa):
                continue
            cur[ckey] = val
            src[ckey] = z
            if not ca and pa and not str(cur.get(akey) or '').strip():
                cur[akey] = pa
                src[akey] = z
            break

    # 2) адреса — если пусто и вторая точка маршрута совпадает; ставка/НДС — если пусто (тот же заказчик)
    for key, other in (('load', 'unload'), ('unload', 'load')):
        if str(cur.get(key) or '').strip():
            continue
        for z, f in pr:
            val = addr(f, key)
            if not val:
                continue
            if str(cur.get(other) or '').strip() and str(f.get(other) or '').strip() \
                    and not _addr_match(str(cur.get(other)), str(f.get(other))):
                continue
            cur[key] = val
            src[key] = z
            break
    for key in ('price', 'nds'):
        if str(cur.get(key) or '').strip():
            continue
        for z, f in pr:
            val = str(f.get(key) or '').strip()
            if val:
                cur[key] = val
                src[key] = z
                break
    return cur, src


def note(src, zid_of=None):
    """Строка админу: что подставили и из какой заявки."""
    if not src:
        return ''
    zb = {}
    for k, z in src.items():
        zb.setdefault(z, []).append(k)
    names = {'load_contact': 'контакт на загрузке', 'unload_contact': 'контакт на выгрузке', 'load': 'адрес загрузки',
             'unload': 'адрес выгрузки', 'price': 'ставка', 'nds': 'НДС'}
    parts = []
    for z, ks in zb.items():
        parts.append(f'{", ".join(names.get(k, k) for k in ks)} — из заявки {z}')
    return '♻️ Подставил из прошлых заявок этого заказчика: ' + '; '.join(parts) + '.'
