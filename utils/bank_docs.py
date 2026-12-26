"""Данные для счёта/акта (Евгений 25.11: счёт — в любой момент, и до начала рейса — предоплата).

Ключ документа: заявка (номер zid) или заказ без заявки ('t<номер заказа>'). До рейса всё берём из заявки,
после — фактическое из заказа (строка таблицы: машина, водитель, маршрут, ставка; дата выгрузки — закрытие).
"""
import datetime

from utils import act_text, armada_docs, bank_store, doc_dates, zayavka_queue as zq, zayavka_store as store


def key_for(zid=None, track_id=None):
    if not zid and track_id:
        zid, _ = zq.for_track(track_id)
        # 3.12 (Евгений: «счёт 81 по №16 есть, а бот не видит»): счёт выставили до привязки заявки — он лежит под
        # «t<номер>», а заявка потом дала заказу другой ключ. Есть запись «t…», а по заявке нет — берём «t…».
        if zid:
            from utils import bank_store
            docs = bank_store.load('docs')
            if zid not in docs and f't{track_id}' in docs:
                return f't{track_id}'
    return zid or f't{track_id}'


def _sheet(track_id):
    from gs.gs import get_track_by_sheet
    from gs.order_write import number
    row = get_track_by_sheet(track_id) + [''] * 20
    amount = next((number(v) for v in (row[14], row[15], row[16]) if str(v).strip() not in ('', '0', '0,00')), 0)
    return {'load_date': row[2], 'car': row[3], 'driver': row[4], 'customer': row[5], 'route': row[6],
            'amount': amount if isinstance(amount, (int, float)) else 0}


def gather(key):
    """Всё для строки и сторон документа; чего нет — пусто (бот спросит)."""
    meta = {} if key.startswith('t') else store.load(key)
    f = meta.get('fields', {})
    track_id = key[1:] if key.startswith('t') else meta.get('track_id')
    num, num_date = act_text.zayavka_no(meta.get('text', ''))
    info = {'key': key, 'track_id': track_id, 'customer': zq.customer_name(f), 'inn': f.get('inn') or '',
            'amount': f.get('price') or 0, 'route': zq.route(f), 'load_date': f.get('date') or '',
            'unload_date': act_text.unload_date(meta.get('text', '')) or f.get('date') or '',
            'car': f.get('car') or '', 'driver': meta.get('rider_name') or '', 'number': num, 'number_date': num_date,
            'hint': act_text.term_hint(meta.get('text', ''))}
    if track_id:
        try:
            s = _sheet(track_id)
            for k in ('car', 'driver', 'route', 'load_date'):
                info[k] = s[k] or info[k]
            info['customer'] = info['customer'] or s['customer']
            info['amount'] = s['amount'] or info['amount']
            info['unload_date'] = bank_store.load('closed').get(str(track_id)) or info['unload_date']
        except Exception:
            pass
    if not info['inn'] and info['customer']:
        from gs.customers import inn_of  # 30.11: заказчик — по ИНН; ИНН по имени, «ИП Фамилия» = полное имя
        info['inn'] = inn_of(info['customer'])
    from utils import requisites  # 25.11: реквизиты заказчика — из заявки, поверх — что админ вставил/сохранено
    saved = bank_store.refresh_client(info['inn'], info['customer']).get('req', {}) if info['inn'] else {}
    info['req'] = {**requisites.parse(meta.get('text', ''), info['inn']), **{k: v for k, v in saved.items() if v}}
    from utils import bot_settings
    info['body'] = bot_settings.load().get('bodies', {}).get(info['car'], 'Борт')
    return info


def text_line(info):
    try:  # 7.12 (Евгений): своё назначение платежа, если админ его поменял (handlers/admin/bank_purpose)
        own = bank_store.load('purpose').get(info.get('key'))
    except Exception:
        own = None
    if own:
        return own
    return act_text.line(info['route'], info['load_date'], info['unload_date'], info['car'], info['driver'],
                         info['body'], info['number'], info['number_date'])


def side(info):
    name = info['customer']
    kind = 'ip' if name.upper().startswith('ИП') or len(info['inn']) == 12 else 'company'
    req = {k: v for k, v in info.get('req', {}).items()
           if k in ('kpp', 'legalAddress', 'accountId', 'bankName', 'bankCorrAccount') and v}
    if kind == 'ip':
        req.pop('kpp', None)
    return {'taxCode': info['inn'], 'type': kind, 'secondSideName': name, **req}


def suggest_number():
    """Следующий номер (Евгений 25.11: продолжать с 77; вручную в банке тоже выставляют — админ подтверждает)."""
    return str(int(bank_store.load('state').get('doc_no', 76)) + 1)


def use_number(number):
    """Запомнить выданный номер: дальше предлагать следующий за ним (если номер числом)."""
    st = bank_store.load('state')
    digits = ''.join(ch for ch in str(number) if ch.isdigit())
    if digits and str(number).isdigit():
        st['doc_no'] = max(int(st.get('doc_no', 76)), int(digits))
        bank_store.save('state', st)
    return str(number)


def create(key, kind, term=None, number=None, extra=()):
    """kind: 'bill' | 'act' | 'both'. Возвращает запись документа. Ошибку банка пробрасывает.
    extra — другие заказы того же заказчика (ключи): ОДИН счёт/акт с позицией на каждый рейс (Евгений 1.12)."""
    from utils import tochka
    info = gather(key)
    infos = [info] + [gather(k) for k in extra]
    order = doc_dates.order(info.get('track_id'))  # 26.12: даты счёта/акта — из заказа АРМАДЫ, если доступен
    st = bank_store.load('state')
    if not st.get('account'):
        st['account'], st['code'] = tochka.account()
        bank_store.save('state', st)
    pos = [act_text.position(text_line(i), i['amount']) for i in infos]
    total = sum(float(i['amount'] or 0) for i in infos)
    doc = bank_store.load('docs').get(key, {})
    rec = {'name': info['customer'], 'inn': info['inn'], 'amount': total, 'track_id': info['track_id'],
           'load_date': info['load_date'], 'doc_date': doc.get('doc_date') or datetime.date.today().isoformat()}
    if info.get('hint'):  # 1.12: условие оплаты в календаре — как в заявке
        rec.update(cond=info['hint'], days=act_text.term_days(info['hint']))
    if extra:  # в календаре одна строка на счёт: оба рейса в условии
        rec.update(group=[key, *extra], cond=f'{len(infos)} рейса: ' + ', '.join(
            f'№{i["track_id"]} ({str(i["load_date"])[:5]}, ' + f'{float(i["amount"] or 0):,.0f}'.replace(',', ' ') + ' ₽)'
            for i in infos)
            + ('; ' + rec['cond'] if rec.get('cond') else ''))
    elif info.get('inn') and bank_store.client(info['inn']).get('term') not in (None, '', '0'):
        known = bank_store.client(info['inn'])['term']  # заявки нет — как у этого заказчика раньше
        rec.update(cond=f'{dict(act_text.TERMS).get(known, known)} с получения документов (как раньше)',
                   days=act_text.term_days(dict(act_text.TERMS).get(known, '')) or None)
    # 26.12 (Евгений: «бот не может через Армаду?»): стандартный счёт/акт создаёт АРМАДА — она сама
    # ставит даты и сохраняет поля. Прямой Точка-API — запасной путь: нет заказа/группа/своё назначение.
    arm = None
    if (kind in ('bill', 'act', 'both') and not extra and str(term or '0') == '0'
            and not bank_store.load('purpose').get(key) and order.get('id')):
        ndoc = number or suggest_number()
        if kind == 'act':
            ndoc = rec.get('bill_no') or doc.get('bill_no') or ndoc
        arm = armada_docs.issue(kind, info, order, ndoc, total)
    if arm and (kind not in ('bill', 'both') or arm.get('billId')) \
            and (kind not in ('act', 'both') or arm.get('actId')):
        use_number(arm['number'])
        if kind in ('bill', 'both'):
            due = act_text.due_date(term, datetime.date.today())
            rec.update(bill=arm['billId'], bill_no=arm['number'], due=due.isoformat() if due else '',
                       status='waiting', term=term or '0')
        if kind in ('act', 'both'):
            rec['act'] = arm['actId']
            try:
                from utils import act_armada_sync
                act_armada_sync.mark_tracks([i['track_id'] for i in infos])
            except Exception:
                logging.exception('акт Точки: синхронизация в Армаду')
    else:
        if kind in ('bill', 'both'):
            due = act_text.due_date(term, datetime.date.today())
            bill = {'Positions': pos, 'totalAmount': total, 'number': use_number(number or suggest_number())}
            bdate = doc_dates.bill_day(order, info)  # счёт — датой заявки (Евгений 26.12)
            if bdate:
                bill['date'] = bdate
            if due:
                bill['paymentExpiryDate'] = due.isoformat()
            rec.update(bill=tochka.create_bill(st['account'], st['code'], side(info), bill), bill_no=bill['number'],
                       due=due.isoformat() if due else '', status='waiting', term=term or '0')
        if kind in ('act', 'both'):
            act = {'Positions': pos, 'totalAmount': total,
                   'number': rec.get('bill_no') or doc.get('bill_no') or use_number(number or suggest_number())}
            adate = doc_dates.act_day(order, info)  # акт — датой окончания перевозки (Евгений 26.12)
            if adate:
                act['date'] = adate
            rec['act'] = tochka.create_act(st['account'], st['code'], side(info), act, rec.get('bill') or doc.get('bill'))
            try:
                from utils import act_armada_sync
                act_armada_sync.mark_tracks([i['track_id'] for i in infos])
            except Exception:
                logging.exception('акт Точки: синхронизация в Армаду')
    if info['inn']:  # запомнить срок и реквизиты заказчика — для следующих счетов (и заказов без заявки)
        bank_store.save_client(info['inn'], name=info['customer'], req=info.get('req', {}),
                               **({'term': term} if term not in (None, '0') else {}))  # «без срока» — не затирает
    saved = bank_store.save_doc(key, **{**doc, **rec})
    for k, i in zip(extra, infos[1:]):  # остальные заказы счёта — ссылаются на тот же счёт/акт
        bank_store.save_doc(k, **{x: saved.get(x) for x in ('bill', 'act', 'bill_no', 'name', 'inn') if saved.get(x)},
                            group_of=key, track_id=i['track_id'], amount=i['amount'])
    if kind in ('bill', 'both'):  # 26.11: строка в «Платёжный календарь»
        from utils import pay_cal
        pay_cal.push(key)
        if extra:  # 1.12: строки остальных рейсов — в эту (одна оплата — одна строка)
            from utils.pay_cal import merge_trips
            merge_trips([i['track_id'] for i in infos[1:]])
    return saved
