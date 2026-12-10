"""Оформление заказного письма (без описи — Евгений 1.12: «опись не нужна!») через API «Почта Бизнес» (otpravka-api.pochta.ru; Евгений 1.12: «мне нужно
оформление отправления тоже»). По спецификации otpravka.pochta.ru/specification:
  заголовки — Authorization: AccessToken <токен>, X-User-Authorization: Basic base64(логин:пароль);
  1) POST /1.0/clean/address — нормализация адреса (годен: quality GOOD/POSTAL_BOX/ON_DEMAND/UNDEF_05,
     validation VALIDATED/OVERRIDDEN/CONFIRMED_MANUALLY);  2) PUT /1.0/user/backlog — заказ;
  3) POST /1.0/user/shipment?sending-date= — партия, заказу присваивается ШПИ (трек);  4) GET /1.0/shipment/{id} — трек;
  5) GET /1.0/forms/{id}/forms — PDF: конверт.  Ключи — только на сервере (files/pochta_otpravka.json, 600)."""
import base64
import datetime
import json
import os

URL = 'https://otpravka-api.pochta.ru'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, 'files', 'pochta_otpravka.json')
GOOD_Q = ('GOOD', 'POSTAL_BOX', 'ON_DEMAND', 'UNDEF_05')
GOOD_V = ('VALIDATED', 'OVERRIDDEN', 'CONFIRMED_MANUALLY')


def load():
    try:
        with open(PATH, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(**data):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    merged = {**load(), **data}  # 1.12: прочитать ДО open(…, 'w') — иначе файл уже пуст и прошлые ключи терялись
    with open(PATH, 'w', encoding='utf-8') as f:
        json.dump(merged, f)
    os.chmod(PATH, 0o600)


def ready():
    c = load()
    return bool(c.get('token') and c.get('login') and c.get('password'))


def _headers():
    c = load()
    key = base64.b64encode(f'{c["login"]}:{c["password"]}'.encode()).decode()
    return {'Authorization': f'AccessToken {c["token"]}', 'X-User-Authorization': f'Basic {key}',
            'Content-Type': 'application/json;charset=UTF-8'}


def _call(method, path, **kw):
    import requests
    r = requests.request(method, URL + path, headers=_headers(), timeout=60, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f'Почта ответила {r.status_code}: {r.text[:300]}')
    return r


def normalize(address):
    """→ словарь адреса Почты; ValueError — адрес Почта не признала годным."""
    a = _call('POST', '/1.0/clean/address', json=[{'id': '1', 'original-address': address}]).json()[0]
    if a.get('quality-code') not in GOOD_Q or a.get('validation-code') not in GOOD_V:
        raise ValueError(f'Почта не признала адрес годным ({a.get("quality-code")}/{a.get("validation-code")}): {address}')
    return a


def pretty(a):
    """Адрес, как его поняла Почта (для проверки глазами перед оформлением). 1.12: Почта сама пишет «литера В»,
    «пом. 8-Н» — свою приставку тогда не добавляем («лит. литера В», «оф. пом. 8-Н» было)."""
    import re

    def part(key, pre):
        v = str(a.get(key) or '').strip()
        return '' if not v else v if re.match(r'(?i)(д|дом|корп|к|стр|лит|литера|пом|помещ|оф|офис|кв)\b\.?', v) else f'{pre} {v}'
    parts = [a.get('index'), a.get('region'), a.get('place') if a.get('place') != a.get('region') else '', a.get('street'),
             part('house', 'д.'), part('corpus', 'корп.'), part('building', 'стр.'), part('letter', 'лит.'),
             part('room', 'помещ.'), part('office', 'оф.')]
    return ', '.join(p for p in parts if p)


def lost(original, a):
    """Что из исходного адреса Почта не взяла: литера, помещение/офис, корпус."""
    import re
    t, out = original.lower(), []
    if re.search(r'лит\w*', t) and not a.get('letter'):
        out.append('литера')
    if re.search(r'помещ|пом\.|офис|оф\.|кв\.', t) and not (a.get('room') or a.get('office')):
        out.append('помещение/офис')
    if re.search(r'корп|\bк\.\s*\d', t) and not a.get('corpus'):
        out.append('корпус')
    return out


def extra(original, a):
    """Литера/помещение/корпус из исходного адреса, если Почта их не взяла → {'letter': 'В', 'room': '8-Н', …}."""
    import re
    out = {}
    m = re.search(r'(?i)лит\w*\.?\s*([А-ЯЁA-Z])\b', original)
    if m and not a.get('letter'):
        out['letter'] = m.group(1).upper()
    m = re.search(r'(?i)(?:помещ\w*|пом)\.?\s*([\w\-/]+)', original)
    if m and not (a.get('room') or a.get('office')):
        out['room'] = m.group(1)
    m = re.search(r'(?i)(?:корп\w*\.?|\bк\.)\s*(\d+\w?)', original)
    if m and not a.get('corpus'):
        out['corpus'] = m.group(1)
    return out


PAYS = ('ONLINE_PAYMENT_MARK', 'CASHLESS', 'STAMP')  # 8.12 (Евгений): «Знак онлайн оплаты» первым — по марке на конверте нет штрихкода
DOCS = ('Счёт', 'Акт', 'ТТН', 'Договор-заявка')  # опись по умолчанию — оригиналы закрывающих документов


def order_body(name, a, order_num, mass=60, ops='', original='', inventory=(), pay='STAMP'):
    """Заказ: заказное письмо (без описи) на адрес a (ответ normalize); чего Почта не взяла — из original."""
    a = {**a, **extra(original, a)} if original else a
    to = {f'{k}-to': a[k] for k in ('region', 'place', 'street', 'house', 'corpus', 'building', 'letter', 'room',
                                     'slash', 'office', 'area', 'location') if a.get(k)}
    return {**to, 'address-type-to': a.get('address-type') or 'DEFAULT', 'index-to': int(a['index']),
            'mail-category': 'ORDERED', 'mail-type': 'LETTER', 'mail-direct': 643, 'mass': mass,  # опись — только по кнопке
            'envelope-type': 'C4',  # 1.12: без типа конверта Почта не печатает бланк (1019); C4 — листы А4 не складывая
            'payment-method': pay,  # 3.12: ONLINE_PAYMENT_MARK — ILLEGAL_PAYMENT_METHOD; перебираем PAYS
            **({'inventory': True, 'goods': {'items': [{'description': d, 'quantity': 1, 'value': 0} for d in inventory]}}
               if inventory else {}),
            'fragile': False, 'recipient-name': name, 'given-name': name, 'order-num': str(order_num),
            **({'postoffice-code': ops} if ops else {})}


def create_letter(name, address, order_num, date=None, inventory=()):
    """→ {'id', 'track', 'batch', 'pdf' (bytes|None)}. Ошибка Почты — исключение с её текстом."""
    a = normalize(address)
    ops = load().get('ops') or ''
    refused = []  # 8.12: что ответила Почта на способы оплаты, которые не приняла — покажем админу
    for pay in PAYS:  # 3.12: способ, которого нет в договоре, Почта отклоняет (ILLEGAL_PAYMENT_METHOD) — следующий
        res = _call('PUT', '/1.0/user/backlog', json=[order_body(name, a, order_num, ops=ops, original=address,
                                                                 inventory=inventory, pay=pay)]).json()
        if res.get('result-ids') or 'ILLEGAL_PAYMENT_METHOD' not in json.dumps(res.get('errors')):
            break
        refused.append(f'{pay}: {json.dumps(res.get("errors"), ensure_ascii=False)[:250]}')
    if not res.get('result-ids'):
        raise RuntimeError(f'Почта не создала письмо: {json.dumps(res.get("errors"), ensure_ascii=False)[:300]}')
    oid = res['result-ids'][0]
    day = (date or datetime.date.today()).isoformat()
    batch = _call('POST', f'/1.0/user/shipment?sending-date={day}&use-online-balance=true', json=[oid]).json()
    name_b = ((batch.get('batches') or [{}])[0]).get('batch-name', '')
    ship = _call('GET', f'/1.0/shipment/{oid}').json()
    track = ship.get('barcode', '')
    remember(order_num, id=oid, track=track, batch=name_b)
    cost = round((ship.get('ground-rate-with-vat') or 0) / 100, 2)  # 8.12: стоимость письма с НДС, ₽ (в API — копейки)
    return {'id': oid, 'track': track, 'batch': name_b, 'index': a.get('index'), 'pay': pay, 'refused': refused, 'cost': cost,
            **finish(oid, name_b)}


from utils.pochta_letters import LETTERS, remember, letter  # noqa: E402,F401  (1.12: вынесено без изменений)


def finish(oid, batch):
    """После партии: электронная Ф103 в отделение (checkin — без неё ОПС может не найти партию) и бланк конверта.
    → {'pdf': bytes|None, 'f103': True/False, 'errors': [текст]} — ошибки не прячем (1.12: конверт не пришёл молча)."""
    out = {'pdf': None, 'f103': False, 'errors': []}
    if batch:
        try:
            ans = _call('POST', f'/1.0/batch/{batch}/checkin', params={'useOnlineBalance': 'true'}).json()
            out['f103'] = bool(ans.get('f103-sent'))
            out['checkin'] = not ans.get('error-code')  # 1.12: «f103-sent: false» без ошибки — партия оформлена (№ списка),
            if out['checkin']:                           # просто Ф103 не ушла в ОПС по e-mail — печатаем и несём сами
                try:
                    r = _call('GET', f'/1.0/forms/{batch}/f103pdf')
                    out['f103pdf'] = r.content if r.content[:4] == b'%PDF' else None
                except Exception as e:
                    out['errors'].append(f'Ф103 PDF: {str(e)[:200]}')
            if not out['f103'] and not out['checkin']:  # 1.12: партия осталась «Создана», а бот молчал — ответ Почты
                hint = (' — проверьте онлайн-баланс «Почта Бизнес» (раздел «Финансы»: подключён и пополнен ли) и повторите /konvert'
                        if 'BALANCE' in str(ans.get('error-code')) else '')
                out['errors'].append(f'Ф103 не отправлена, Почта ответила: {json.dumps(ans, ensure_ascii=False)[:200]}{hint}')
        except Exception as e:
            out['errors'].append(f'Ф103: {str(e)[:200]}')
    for path, params in ((f'/1.0/forms/{oid}/forms', {'print-type': 'PAPER'}), (f'/1.0/forms/{oid}/forms', {})):
        try:
            r = _call('GET', path, params=params)
            if r.content[:4] == b'%PDF':
                out['pdf'] = r.content
                break
            out['errors'].append(f'бланк: не PDF ({r.content[:80]!r})')
        except Exception as e:
            out['errors'].append(f'бланк: {str(e)[:200]}')
    if not out['pdf'] and out.get('checkin'):  # 1.12: бланк не строится (1019) — пакет партии: Ф103 и бланки (zip)
        try:
            r = _call('GET', f'/1.0/forms/{batch}/zip-all')
            if r.content[:2] == b'PK':
                out['zip'] = r.content
        except Exception as e:
            out['errors'].append(f'пакет документов: {str(e)[:200]}')
    if out['pdf']:
        out['errors'] = [x for x in out['errors'] if not x.startswith('бланк')]
    return out
