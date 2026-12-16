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
import threading

from utils import bank_store

KEY = 'armada_sync'
MSK = datetime.timezone(datetime.timedelta(hours=3))
_tok = {'value': '', 'exp': 0.0}
_lock = threading.Lock()
_odo = {}  # start-одометр по заказу бота (на случай, если в АРМАДА его ещё нет)


def cfg():
    return bank_store.load(KEY) or {}


def mapped(tid):
    o = (cfg().get('orders') or {}).get(str(tid))
    return str(o) if o else ''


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
