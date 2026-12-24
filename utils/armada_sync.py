"""Связка бот → АРМАДА (staging, 16.12): факты рейса из бота сами пишутся в заказ АРМАДА.

Зачем: водитель работает в боте (Выехал → На загрузке → Загрузился → выгрузка → Закрыть заказ), а заказ
в АРМАДА должен обновляться сам — статус/времена/одометры/факты выгрузки/ЭТрН-статусы — чтобы Канбан /a,
кабинет водителя /v и /z видели реальный ход рейса (аудит 15.12: «Связка бот ↔ АРМАДА»).

Настройки — files/bank/armada_sync.json (bank_store 'armada_sync'):
  {'enabled': true, 'url': 'https://staging.app.armada.sx/armada-api',
   'login': '7802655283', 'pin': '…', 'orders': {'27': '<orderId в АРМАДА>'}}
Пока связка включается по заказу (orders: номер заказа бота → id заказа АРМАДА). Ошибки сети/АРМАДА
не ломают работу водителя: всё в фоне (push_bg) и только в лог."""
import datetime
import logging
import os
import re
import threading

from utils import bank_store
from utils import armada_sync_replace
from utils.armada_sync_points import route_points

KEY = 'armada_sync'
MSK = datetime.timezone(datetime.timedelta(hours=3))
_tok = {'value': '', 'exp': 0.0}
_lock = threading.Lock()
_odo = {}  # start-одометр по заказу бота (на случай, если в АРМАДА его ещё нет)
_space = {'value': '', 'exp': 0.0}
_client_lock = threading.RLock()


def cfg():
    return bank_store.load(KEY) or {}


def mapped(tid):
    """ID заказа АРМАДА по треку бота (карта/заявка); логика — в armada_track_map."""
    from utils import armada_track_map
    return armada_track_map.mapped(tid)


def _http(method, path, body=None, token=''):
    import requests
    base = str(cfg().get('url') or '').rstrip('/')
    if not base:
        raise RuntimeError('armada_sync: url не настроен')
    r = requests.request(method, base + path, json=body, timeout=20,
                         headers=({'Authorization': 'Bearer ' + token} if token else {}))
    if r.status_code >= 400:
        raise RuntimeError(f'АРМАДА {method} {path}: {r.status_code} {r.text[:200]}')
    return r.json() if r.text else {}


def _token(force=False):
    with _lock:
        if not force and _tok['value'] and _tok['exp'] > datetime.datetime.now().timestamp():
            return _tok['value']
        c = cfg()
        d = _http('POST', '/auth/verify-admin', {'login': c.get('login'), 'pin': c.get('pin')})
        tok = d.get('token') or ''
        try:  # супер-токен: читать заказ по id и писать в нужный space (staging)
            e = _http('POST', '/auth/super-elevate', {'pin': c.get('pin')}, token=tok)
            tok = e.get('token') or tok
        except Exception:
            logging.warning('АРМАДА: супер-токен не получили — пишу обычным токеном логиста')
        _tok.update({'value': tok, 'exp': datetime.datetime.now().timestamp() + 15 * 60})
        return tok


def _call(method, path, body=None):
    """Запрос с токеном; при 401/403 (протух супер-токен) — перелогиниться и повторить один раз."""
    try:
        return _http(method, path, body, token=_token())
    except RuntimeError as e:
        if ' 401 ' in str(e) or ' 403 ' in str(e):
            return _http(method, path, body, token=_token(force=True))
        raise


def space_id(force=False):
    """Пространство АРМАДЫ для этого бота. Сначала spaceId из конфига, иначе ищем по ИНН в /admin/super/hub."""
    c = cfg()
    if c.get('spaceId'):
        return str(c.get('spaceId'))
    with _lock:
        if not force and _space['value'] and _space['exp'] > datetime.datetime.now().timestamp():
            return _space['value']
    hub = _call('GET', '/admin/super/hub')
    p = hub.get('payload') if isinstance(hub, dict) and isinstance(hub.get('payload'), dict) else hub
    spaces = (p or {}).get('spaces') or []
    login = str(c.get('login') or '').strip()
    sp = next((s for s in spaces if s and str(s.get('inn') or '') == login), None)
    if not sp:
        sp = next((s for s in spaces if s and str(s.get('name') or '').startswith('ООО «Армада')), None)
    if not sp or not sp.get('id'):
        raise RuntimeError('armada_sync: не нашёл пространство АРМАДЫ (spaceId/ИНН)')
    with _lock:
        _space.update({'value': str(sp['id']), 'exp': datetime.datetime.now().timestamp() + 6 * 3600})
    return str(sp['id'])


def _client_bank(client):
    req = client.get('req') or {}
    account = str(req.get('accountId') or '')
    bank = {}
    if '/' in account:
        bank['bankAccount'], bank['bankBik'] = [x.strip() for x in account.split('/', 1)]
    elif account:
        bank['bankAccount'] = account.strip()
    for src, dst in (('bankBik', 'bankBik'), ('bankCorrAccount', 'bankCorrAccount'), ('bankName', 'bankName')):
        if req.get(src):
            bank[dst] = str(req[src]).strip()
    return {k: v for k, v in bank.items() if v}


def _client_payload(inn, client, space):
    req = client.get('req') or {}
    legal = str(req.get('legalAddress') or '').strip()
    postal = str(client.get('post_address') or '').strip()
    if postal.lower().startswith('совпадает'):
        postal = legal
    payload = {
        'id': f'bot-client-{inn}',
        'spaceId': space,
        'name': str(client.get('name') or '').strip(),
        'inn': str(inn),
        'roles': ['customer'],
        'kpp': str(req.get('kpp') or '').strip(),
        'ogrn': str(req.get('ogrn') or '').strip(),
        'address': legal,
        'postalAddress': postal,
        'bank': _client_bank(client),
    }
    return {k: v for k, v in payload.items() if v not in ('', None, {}, [])} | {'id': payload['id'], 'spaceId': space, 'inn': str(inn)}


def _merge_missing(base, patch):
    """Заполняем только пустые поля: ручные/уже известные данные АРМАДЫ не затираем."""
    out = dict(base or {})
    for k, v in (patch or {}).items():
        if k == 'bank' and isinstance(v, dict):
            old = dict(out.get('bank') or {})
            for bk, bv in v.items():
                if bv and not old.get(bk):
                    old[bk] = bv
            out[k] = old
        elif v not in ('', None, [], {}) and out.get(k) in ('', None, [], {}):
            out[k] = v
    return out


def push_client(inn):
    """Контрагент из бота → компания в АРМАДЕ (роль «Заказчик»). Идемпотентно по ИНН."""
    c = cfg()
    if not c.get('enabled'):
        return {'ok': False, 'why': 'disabled'}
    inn = str(inn or '').strip()
    if not inn.isdigit() or len(inn) not in (10, 12):
        return {'ok': False, 'why': 'bad_inn'}
    client = bank_store.client(inn)
    if not client or not str(client.get('name') or '').strip():
        return {'ok': False, 'why': 'no_client'}
    _client_lock.acquire()
    try:
        sid = space_id()
        data = _client_payload(inn, client, sid)
        lst = (_call('GET', f'/spaces/{sid}/companies') or {}).get('companies') or []
        existing = next((x for x in lst if x and str(x.get('inn') or '') == inn), None)
        # если тот же ИНН уже есть в другом кабинете, туда не лезем — пусть будет видно в логе
        if existing:
            roles = list(dict.fromkeys(list(existing.get('roles') or []) + ['customer']))
            merged = _merge_missing(existing, data)
            merged['id'] = existing['id']
            merged['roles'] = roles
            if merged == existing:
                return {'ok': True, 'created': False, 'unchanged': True, 'id': existing['id'], 'inn': inn, 'spaceId': sid}
            res = _call('PATCH', f'/companies/{existing["id"]}', {'company': merged})
            return {'ok': True, 'created': False, 'id': existing['id'], 'inn': inn, 'spaceId': sid, 'res': res}
        res = _call('POST', f'/spaces/{sid}/companies', {'company': data})
        return {'ok': True, 'created': True, 'id': data['id'], 'inn': inn, 'spaceId': sid, 'res': res}
    except Exception as e:
        logging.warning('АРМАДА: контрагент %s не передан: %s', inn, str(e)[:300])
        return {'ok': False, 'why': str(e)[:300], 'inn': inn}
    finally:
        _client_lock.release()


def push_client_bg(inn):
    """После сохранения карточки заказчика — в фоне, не задерживает бота."""
    def run():
        try:
            push_client(inn)
        except Exception:
            logging.exception('АРМАДА: контрагент %s', inn)
    if not cfg().get('enabled'):
        return
    threading.Thread(target=run, daemon=True).start()


def push_all_clients_bg():
    """Разовая/стартовая досылка всех карточек заказчиков (в фоне)."""
    if not cfg().get('enabled'):
        return
    def run():
        try:
            for inn in list((bank_store.load('clients') or {}).keys()):
                push_client(inn)
        except Exception:
            logging.exception('АРМАДА: контрагенты — досылка')
    threading.Thread(target=run, daemon=True).start()


def _ru_date(v):
    if isinstance(v, datetime.date):
        return v
    s = str(v or '').strip()
    for fmt in ('%d.%m.%Y', '%Y-%m-%d'):
        try:
            return datetime.datetime.strptime(s[:10], fmt).date()
        except ValueError:
            continue
    return None


def _ru_time(v):
    m = re.match(r'\s*(\d{1,2})\s*[,.:]\s*(\d{2})\s*', str(v or ''))
    return f'{int(m.group(1)):02d}:{m.group(2)}' if m else ''


def _request_vehicle_at(fields):
    d = _ru_date((fields or {}).get('date'))
    t = _ru_time((fields or {}).get('time'))
    if not d or not t:
        return ''
    return f'{d.isoformat()}T{t}:00+03:00'


def _contact_split(value):
    s = str(value or '').strip()
    if not s:
        return '', ''
    try:
        from utils import mail_contact
        name, phone = mail_contact.parse(s)
        if phone:
            return name or '', phone
    except Exception:
        pass
    m = re.search(r'(?:\+7|8)[\d\s()\-]{9,}\d', s)
    if m:
        return s[:m.start()].strip(' ,;:-'), m.group().strip()
    return s, ''


def _cargo_numbers(cargo):
    s = str(cargo or '')
    out = {}
    m = re.search(r'вес\s*(?:общий\s*)?([\d.,]+)\s*(т|тонн|кг)', s, re.I)
    if m:
        n = float(m.group(1).replace(',', '.'))
        out['reqPayloadTons'] = round(n / 1000.0, 3) if m.group(2).lower() == 'кг' else n
    m = re.search(r'(\d+(?:[.,]\d+)?)\s*[*x×]\s*(\d+(?:[.,]\d+)?)\s*[*x×]\s*(\d+(?:[.,]\d+)?)', s)
    if m:
        out['reqLengthM'], out['reqWidthM'], out['reqHeightM'] = [float(x.replace(',', '.')) for x in m.groups()]
    return out


def _request_order_payload(zid, meta, own, customer, client_name, sid):
    f = meta.get('fields') or {}
    load_name, load_phone = _contact_split(f.get('load_contact'))
    unload_name, unload_phone = _contact_split(f.get('unload_contact'))
    cargo = str(f.get('cargo') or '').strip()
    if f.get('requirements'):
        cargo = (cargo + ('\n' if cargo else '') + 'Требования: ' + str(f['requirements'])).strip()
    order = {
        'id': f'bot-z-{zid}',
        'spaceId': sid,
        'ownCompanyId': own.get('id'),
        'ownCompanyName': own.get('name') or '',
        'customerId': customer.get('id'),
        'customer': client_name or str(f.get('customer') or ''),
        'customerInn': str(f.get('inn') or ''),
        'executorType': 'logist',
        'fulfillment': 'logist',
        'source': 'bot',
        'createdAt': datetime.datetime.now(MSK).isoformat(),
        'priceForClient': f.get('price') if isinstance(f.get('price'), (int, float)) else None,
        'cargoDescription': cargo,
    }
    if f.get('load'):
        order['loadingAddress'] = str(f.get('load'))
    if f.get('unload'):
        order['unloadingAddress'] = str(f.get('unload'))
    # 23.12: кругорейс — передаём все точки заявки в Армаду (порядок загрузка/выгрузка поочерёдно)
    from utils.route_points import build_points
    _pts = build_points(f)
    if len(_pts) > 2:
        order['routePoints'] = [{'kind': ('loading' if x['kind'] == 'load' else 'unloading'), 'address': x['address']} for x in _pts]
    if load_name:
        order['loadingContactName'] = load_name
    if load_phone:
        order['loadingContactPhone'] = load_phone
    if unload_name:
        order['unloadingContactName'] = unload_name
    if unload_phone:
        order['unloadingContactPhone'] = unload_phone
    if f.get('contact_name'):
        order['contactName'] = str(f.get('contact_name'))
    if f.get('contact_phone'):
        order['contactPhone'] = str(f.get('contact_phone'))
    va = _request_vehicle_at(f)
    if va:
        order['vehicleAt'] = va
    order.update(_cargo_numbers(cargo))
    route = route_points(f)
    if route:
        order['routePoints'] = route
    return {k: v for k, v in order.items() if v not in ('', None, {}, [])}


def push_request_draft(zid):
    # Заявка из бота -> черновик заказа в АРМАДЕ (номер не выдаём; логист проверит/дополнит).
    if not cfg().get('enabled'):
        return {'ok': False, 'why': 'disabled'}
    from utils import zayavka_store
    meta = zayavka_store.load(zid)
    if not meta or meta.get('cancelled') or meta.get('track_id'):
        return {'ok': False, 'why': 'skip'}
    f = meta.get('fields') or {}
    inn = str(f.get('inn') or '').strip()
    if not inn:
        return {'ok': False, 'why': 'no_inn'}
    client = bank_store.client(inn)
    client_name = str((client or {}).get('name') or f.get('customer') or '').strip()
    rc = push_client(inn)
    if not rc.get('ok'):
        return {'ok': False, 'why': 'client_' + str(rc.get('why') or '')}
    try:
        sid = space_id()
        lst = (_call('GET', f'/spaces/{sid}/companies') or {}).get('companies') or []
        customer = next((x for x in lst if x and str(x.get('inn') or '') == inn), None)
        own = next((x for x in lst if x and 'own' in (x.get('roles') or [])), None)
        if not customer or not own:
            return {'ok': False, 'why': 'company_not_found'}
        order = _request_order_payload(zid, meta, own, customer, client_name, sid)
        new_oid = order['id']
        target = str(meta.get('armada_order_id') or '').strip() or new_oid
        prev = ''
        existing = None
        if target == new_oid:
            for _score, pz, candidate in armada_sync_replace.candidates(zid, meta):
                try:
                    got = (_call('GET', f'/admin/super/orders/{candidate}') or {}).get('order') or None
                except Exception as e:
                    if ' 404 ' not in str(e):
                        raise
                    got = None
                if got:
                    target, prev, existing = candidate, pz, got
                    break
        if target != new_oid:
            order['id'] = target
        oid = target
        replacement = oid != new_oid
        if existing is None:
            try:
                existing = (_call('GET', f'/admin/super/orders/{oid}') or {}).get('order') or None
            except Exception as e:
                if ' 404 ' not in str(e):
                    raise
        if existing:
            if replacement:
                if not armada_sync_replace.replaceable(existing):
                    return {'ok': True, 'id': oid, 'skipped': 'already_started', 'previous': prev}
                merged = armada_sync_replace.merge(existing, order, oid)
            else:
                # тот же заказ: уже настоящий/подтверждён — только дополняем пустое
                if existing.get('sequentialNumber') or existing.get('closedAt') or existing.get('cancelledAt') or existing.get('driverName') or existing.get('vehiclePlate') or existing.get('startOdometer') is not None:
                    return {'ok': True, 'id': oid, 'skipped': 'already_started'}
                merged = _merge_missing(existing, order)
            merged['id'] = oid
            result = {'ok': True, 'id': oid, 'unchanged': True}
            if merged != existing:
                res = _call('PATCH', f'/admin/orders/{oid}', {'order': merged})
                result = {'ok': True, 'id': oid, 'updated': True, 'res': res}
            zayavka_store.save(zid, armada_order_id=oid)
            if prev:
                zayavka_store.save(prev, replaced_by=zid)
                result['previous'] = prev
            return result
        res = _call('POST', '/admin/orders', {'order': order})
        zayavka_store.save(zid, armada_order_id=oid)
        return {'ok': True, 'id': oid, 'created': True, 'res': res}
    except Exception as e:
        logging.warning('АРМАДА: черновик заявки %s не передан: %s', zid, str(e)[:300])
        return {'ok': False, 'why': str(e)[:300], 'zid': zid}


def push_request_draft_bg(zid):
    if not cfg().get('enabled'):
        return
    def run():
        try:
            push_request_draft(zid)
        except Exception:
            logging.exception('АРМАДА: черновик заявки %s', zid)
    threading.Thread(target=run, daemon=True).start()


def push_recent_requests_bg(days=1):
    # Досылка свежих заявок из бота (старт/обновление): черновики, если ещё не привязаны к заказу.
    if not cfg().get('enabled'):
        return
    def run():
        try:
            from utils import zayavka_store, mail_thread_update
            # сначала перечитать переписку свежих заявок: там могут быть дополнения (контакт/время/маршрут)
            try:
                mail_thread_update.recheck_recent(days)
            except Exception:
                logging.exception('АРМАДА: перечитка переписки перед черновиками')
            today = datetime.datetime.now(MSK).date()
            for name in sorted(os.listdir(zayavka_store.BASE)):
                m = re.match(r'^(\d{4})(\d{2})(\d{2})-', name)
                if not m:
                    continue
                try:
                    day = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                    if (today - day).days > days:
                        continue
                    push_request_draft(name)
                except Exception:
                    logging.exception('АРМАДА: свежая заявка %s', name)
        except Exception:
            logging.exception('АРМАДА: досылка заявок')
    threading.Thread(target=run, daemon=True).start()


def _get_order(oid):
    d = _call('GET', f'/admin/super/orders/{oid}')
    return d.get('order') or {}


def _patch(oid, order):
    d = _call('PATCH', f'/admin/orders/{oid}', {'order': order})
    return d.get('order') or order


def _iso_tt(v):
    """'2026-12-16T13:02' (trip_times) → '2026-12-16T13:02:00+03:00'."""
    s = str(v or '').strip()
    if not s:
        return ''
    if len(s) == 16 and s[10] == 'T':
        return s + ':00+03:00'
    return s


def _iso_dt(date_s, time_s):
    """'2026-12-16' + '14:20' → ISO МСК или ''."""
    d, t = str(date_s or '').strip(), str(time_s or '').strip()
    if not d or not t:
        return ''
    return f'{d}T{t[:5]}:00+03:00'


def _facts(tid, extra):
    """Что бот знает о заказе: времена/факты выгрузки из files/bank + переданное явно."""
    from utils import trip_times, unload_facts
    f = {}
    tt = trip_times.get(tid) or {}
    if tt.get('depart'):
        f['depart_at'] = _iso_tt(tt['depart'])
    if tt.get('arrive'):
        f['arrive_at'] = _iso_tt(tt['arrive'])
    if tt.get('finish'):
        f['closed_at'] = _iso_tt(tt['finish'])
    uf = unload_facts.get(tid) or {}
    if uf:
        f['unload_arrive'] = _iso_dt(uf.get('arrive_date'), uf.get('arrive_time'))
        f['unload_start'] = _iso_dt(uf.get('unload_start_date'), uf.get('unload_start_time'))
        f['unload_depart'] = _iso_dt(uf.get('depart_date'), uf.get('depart_time'))
        f['cargo'] = uf.get('cargo_condition') or ''
        f['remarks'] = uf.get('remarks') or ''
    f.update({k: v for k, v in extra.items() if v not in (None, '')})
    for k in ('depart_at', 'arrive_at', 'closed_at'):  # '2026-12-16T13:02' → ISO с поясом МСК
        if f.get(k):
            f[k] = _iso_tt(f[k])
    return f


def _apply(o, f, tid):
    """Собрать изменения для заказа АРМАДА из фактов бота (только то, что ещё не заполнено/изменилось)."""
    ch = {}
    if o.get('closedAt') or o.get('cancelledAt'):
        return ch  # 16.12: закрытый/отменённый заказ фактами рейса не трогаем вообще (даже одометром)

    def put(k, v, only_empty=False):
        if v in (None, '', 0) and not isinstance(v, bool):
            return
        cur = o.get(k)
        if only_empty and cur not in (None, ''):
            return
        if cur != v:
            ch[k] = v

    dep, arr = f.get('depart_at'), f.get('arrive_at')
    if dep and not o.get('departAt'):
        put('departAt', dep)
    if arr and not o.get('arrivedAt'):
        put('arrivedAt', arr)
    so = f.get('start_odo') or _odo.get(str(tid))
    if so and not o.get('startOdometer'):
        put('startOdometer', int(so))
    if so and not o.get('departOdometer') and dep:
        put('departOdometer', int(so))  # в боте одометр один (на погрузке) — ставим и на выезд, если пусто
    if f.get('loaded_at'):
        put('loadedAt', f['loaded_at'], only_empty=True)
        put('loadedDepartAt', f['loaded_at'], only_empty=True)
    if f.get('unload_arrive'):
        put('endAt', f['unload_arrive'], only_empty=True)
    if f.get('end_odo'):
        put('endOdometer', int(f['end_odo']))
        if o.get('startOdometer') and not o.get('loadedKm'):
            put('loadedKm', max(0, int(f['end_odo']) - int(o['startOdometer'])))
    if f.get('cargo'):
        put('unloadCargoCondition', f['cargo'])
    if f.get('remarks'):
        put('unloadRemarks', f['remarks'])
    if f.get('fuel_liters'):
        put('refueled', True)
        put('fuelLiters', float(f['fuel_liters']))
        if f.get('fuel_price'):
            put('fuelPricePerLiter', float(f['fuel_price']))
            put('fuelTotalCost', round(float(f['fuel_liters']) * float(f['fuel_price']), 2))
        if f.get('fuel_full'):
            put('refuelFull', True)
        if f.get('fuel_type'):
            put('fuelType', f['fuel_type'])
    if f.get('closed_at'):
        put('closedAt', f['closed_at'], only_empty=True)
    if f.get('closed_at') and not o.get('status') == 'closed':
        ch['status'] = 'closed'
    elif (f.get('closed_at') or o.get('closedAt')) and o.get('status') != 'closed':
        ch['status'] = 'closed'
    elif f.get('start_odo') or f.get('arrive_at') or o.get('startOdometer') or o.get('arrivedAt'):
        if o.get('status') in ('new', 'assigned', 'inbox'):
            ch['status'] = 'in_progress'
    elif o.get('driverName') and o.get('status') in ('new', 'inbox'):
        ch['status'] = 'assigned'
    return ch


def _etrn_progress(o, f):
    """ЭТрН-заготовка: водительский НЭП и статусы перевозчика (T2/T4), T1 заказчик уже подписал.
    Возвращает список изменений заказа (может быть 2 шага: сначала НЭП, потом титул — guard проверяет цепочку)."""
    et = o.get('etrn')
    if not isinstance(et, dict) or not et.get('externalId'):
        return []
    t = dict(et.get('tituls') or {})
    ts = dict(et.get('titulsSignedAt') or {})
    nep = dict(o.get('etrnDriverNep') or {})
    driver = str(o.get('driverName') or 'Водитель')
    now = datetime.datetime.now(MSK).strftime('%Y-%m-%dT%H:%M:%S+03:00')
    steps = []
    # «сдал» — по убытию с выгрузки: если NEP уже стоял по прибытию (ранний синк), уточняем на время убытия
    if f.get('unload_depart') and nep.get('unloadAt') and nep.get('unloadAt') != f['unload_depart']:
        nep['unloadAt'] = f['unload_depart']
        steps.append({'etrnDriverNep': dict(nep)})
    if f.get('loaded_at') and not nep.get('loadAt'):
        nep['loadAt'] = f['loaded_at']
        nep['loadBy'] = driver
        steps.append({'etrnDriverNep': dict(nep)})
        if t.get('t1') == 'signed' and t.get('t2') != 'signed':
            t['t2'] = 'signed'; ts['t2'] = now
            et2 = dict(et); et2['tituls'] = dict(t); et2['titulsSignedAt'] = dict(ts)
            steps.append({'etrnDriverNep': dict(nep), 'etrn': et2})
    unload_at = f.get('unload_depart') or f.get('closed_at') or f.get('unload_arrive')
    if unload_at and not nep.get('unloadAt') and nep.get('loadAt'):
        nep['unloadAt'] = unload_at
        nep['unloadBy'] = driver
        steps.append({'etrnDriverNep': dict(nep)})
        if t.get('t2') == 'signed' and t.get('t4') != 'signed':
            t['t4'] = 'signed'; ts['t4'] = now
            et2 = dict(et); et2['tituls'] = dict(t); et2['titulsSignedAt'] = dict(ts)
            steps.append({'etrnDriverNep': dict(nep), 'etrn': et2})
        if t.get('t4') == 'signed' and t.get('t3') != 'signed':
            t['t3'] = 'signed'; ts['t3'] = now
            et2 = dict(et); et2['tituls'] = dict(t); et2['titulsSignedAt'] = dict(ts)
            et2['status'] = 'signed'
            steps.append({'etrnDriverNep': dict(nep), 'etrn': et2})
    return steps


def push(tid, **extra):
    """Синхронно: факты заказа бота → заказ АРМАДА. → {ok, fields} (или {ok: False, why})."""
    c = cfg()
    if not c.get('enabled'):
        return {'ok': False, 'why': 'disabled'}
    oid = mapped(tid)
    if not oid:
        return {'ok': False, 'why': 'no_mapping'}
    if extra.get('start_odo'):
        _odo[str(tid)] = int(extra['start_odo'])
    try:
        o = _get_order(oid)
        if not o:
            return {'ok': False, 'why': 'order_not_found'}
        f = _facts(tid, extra)
        ch = _apply(o, f, tid)
        applied = list(ch)
        if ch:
            o = _patch(oid, {**o, **ch})
        for st in _etrn_progress(o, f):
            o = _patch(oid, {**o, **st})
            applied += list(st)
        return {'ok': True, 'order': oid, 'fields': applied}
    except Exception as e:
        logging.warning('АРМАДА: связка (заказ бота %s): %s', tid, e)
        return {'ok': False, 'why': str(e)[:200]}


def push_bg(tid, **extra):
    """В фоне (не задерживает и не ломает шаг водителя)."""
    def run():
        try:
            r = push(tid, **extra)
            if r.get('ok') and r.get('fields'):
                logging.info('АРМАДА: заказ бота %s → %s: %s', tid, r.get('order'), ', '.join(map(str, r['fields'])))
        except Exception:
            logging.exception('АРМАДА: связка (заказ бота %s)', tid)
    threading.Thread(target=run, daemon=True).start()
