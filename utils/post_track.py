"""📬 Отслеживание писем Почты России для «Платёжного календаря» (Евгений 1.12: «письма уже получены, а статус
„ожидает документы“ до сих пор»). Бот сам смотрит треки из столбца M: вручено — дата в G «Получение контрагентом»
(от неё считается срок оплаты), принято в отделении — дата в F, если пусто.
Доступ: официальный API Почты (tracking.pochta.ru → «Доступ к API», бесплатно до 100 запросов в сутки) —
в config.py: POCHTA_LOGIN, POCHTA_PASSWORD. Без них — открытая страница отслеживания pochta.ru (может не пустить)."""
import datetime
import json
import logging
import re

SOAP_URL = 'https://tracking.russianpost.ru/rtm34'
WEB_URL = 'https://www.pochta.ru/api/tracking/api/v1/trackings/by-barcodes?language=ru&track-numbers={}'
BODY = ('<soap:Envelope xmlns:soap="http://www.w3.org/2003/05/soap-envelope" '
        'xmlns:oper="http://russianpost.org/operationhistory" xmlns:data="http://russianpost.org/operationhistory/data">'
        '<soap:Header/><soap:Body><oper:getOperationHistory><data:OperationHistoryRequest>'
        '<data:Barcode>{track}</data:Barcode><data:MessageType>0</data:MessageType><data:Language>RUS</data:Language>'
        '</data:OperationHistoryRequest><data:AuthorizationHeader soap:mustUnderstand="1">'
        '<data:login>{login}</data:login><data:password>{password}</data:password></data:AuthorizationHeader>'
        '</oper:getOperationHistory></soap:Body></soap:Envelope>')


def _soap(track, login, password):
    """[(тип, дата 'YYYY-MM-DD', название)]: тип 1 — приём, 2 — вручение."""
    import requests
    from xml.sax.saxutils import escape
    r = requests.post(SOAP_URL, timeout=30, headers={'Content-Type': 'application/soap+xml;charset=UTF-8'},
                      data=BODY.format(track=track, login=escape(login), password=escape(password)).encode())
    r.raise_for_status()
    out = []
    for rec in re.findall(r'<(?:\w+:)?historyRecord>(.*?)</(?:\w+:)?historyRecord>', r.text, re.S):
        t = re.search(r'<(?:\w+:)?OperType>.*?<(?:\w+:)?Id>(\d+)</', rec, re.S)
        n = re.search(r'<(?:\w+:)?OperType>.*?<(?:\w+:)?Name>([^<]*)</', rec, re.S)
        d = re.search(r'<(?:\w+:)?OperDate>(\d{4}-\d{2}-\d{2})', rec)
        if t and d:
            out.append((int(t.group(1)), d.group(1), n.group(1) if n else ''))
    return out


API_URL = 'https://postapi.pochta.ru/tracking/api/external/v1/info'
GOT = r'(?i)^\s*(?:вручен[оа]|вручен|вручение\s+адресату)\b'  # 16.12: только «Вручено»/«Вручение адресату»; НЕ «Вручение разрешено» (оно до вручения!) и не «место вручения»
SENT = r'(?i)^\s*(?:принят[оа]?|при[её]м)\b'  # 16.12: только «Принято/Приём/Принято в отделении связи», НЕ «Покинуло место приема»
NOT_YET = r'(?i)не\s+принят|присвоен\s+трек'


def _api(track, token):
    """1.12: API трекинга по токену (кабинет «Почта Бизнес» → Интеграция → API Трекинга, спецификация «Единичный
    доступ»): GET …/info?barcodeList=трек, Authorization: ApiKey токен. → [(тип, дата, название)] как у _soap."""
    import requests
    r = requests.get(API_URL, params={'barcodeList': track}, timeout=30,
                     headers={'Authorization': f'ApiKey {token}', 'Content-Type': 'application/json', 'Language': 'RU'})
    r.raise_for_status()
    out = []

    def walk(x):
        if isinstance(x, dict):
            for item in x.get('originTrackingHistoryItems') or []:
                text = ' '.join(str(item.get(k) or '') for k in ('humanStatus', 'humanOperationStatus')).strip()
                date = str(item.get('date') or '')[:10]
                if re.match(r'\d{4}-\d{2}-\d{2}', date):  # код операции Почты: 1 — приём, 2 — вручение
                    if re.search(NOT_YET, text):  # 2.12: «Присвоен трек-номер, отправление ещё не принято» — не отправлено
                        kind = 0
                    elif re.search(GOT, text):
                        kind = 2
                    elif re.search(SENT, text):  # 16.12: kind=1 только «Принято/Приём»
                        kind = 1
                    else:  # код операции Почты: 1 — приём, 2 — вручение; остальное — 0 (прибытие/неудача/разрешено)
                        kind = item.get('operationType') if item.get('operationType') in (1, 2) else 0
                    out.append((kind, date, text[:80]))
            for v in x.values():
                if isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(r.json())
    return out


def _web(track):
    """То же по открытой странице отслеживания (формат может меняться — разбираем осторожно)."""
    import requests
    r = requests.get(WEB_URL.format(track), timeout=30, headers={'User-Agent': 'Mozilla/5.0'})
    r.raise_for_status()
    out = []

    def walk(x):
        if isinstance(x, dict):
            text = ' '.join(str(x.get(k, '')) for k in ('humanStatus', 'operationType', 'title', 'operationName'))
            date = str(x.get('date') or x.get('operationDate') or '')[:10]
            if re.match(r'\d{4}-\d{2}-\d{2}', date) and text.strip():
                kind = 2 if re.search(GOT, text) else 1 if re.search(SENT, text) else 0
                out.append((kind, date, text.strip()[:80]))
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(json.loads(r.text))
    return out


def _otpravka(track):
    """7.12 (Евгений: «отправляли через Почту Бизнес — узнай там»): письма, оформленные ботом через «Почта Бизнес»,
    видны в его же API: GET /1.0/shipment/search?query=трек → последняя операция (человеческое название). Публичный трекинг
    на такие треки отвечает 500. → [(тип, дата, название)], тип 1 — только «Принято/Приём», 2 — вручено;
    прибытие/неудача/«вручение разрешено» — тип 0 (16.12: раньше любой статус кроме вручения был 1 → F бралась из прибытия)."""
    from utils import pochta_otpravka as po
    if not po.ready():
        return []
    out = []
    for x in po._call('GET', '/1.0/shipment/search', params={'query': track}).json() or []:
        if str(x.get('barcode')) != track:
            continue
        text = str(x.get('human-operation-name') or '').strip()
        date = str(x.get('arrival-date') or '')[:10]
        if text and re.match(r'\d{4}-\d{2}-\d{2}', date):
            out.append((2 if re.search(GOT, text) else 1 if re.search(SENT, text) else 0, date, text[:80]))
    return out


def history(track):
    """16.12 (ЗСД/Мирончук: «Получено» от Почта Бизнес — это «прибыло в место вручения», а не вручение):
    сначала полный трекинг Почты (postapi: видно «Вручение адресату»), и только если пусто — API «Почта Бизнес». """
    pub = []
    try:
        pub = _history_public(track) or []
    except Exception:
        logging.warning('Почта России: трек %s — полный трекинг не ответил, пробую «Почта Бизнес»', track)
    if pub:
        return pub
    try:
        return _otpravka(track) or []
    except Exception:
        logging.exception('Почта: трек %s — не удалось получить историю', track)
        return []


def _history_public(track):
    try:
        import config
        login, password = getattr(config, 'POCHTA_LOGIN', None), getattr(config, 'POCHTA_PASSWORD', None)
        token = getattr(config, 'POCHTA_TOKEN', None)
    except Exception:
        login = password = token = None
    if not token:  # 1.12: токен из письма с настройками (utils/pochta_token) — хранится на сервере, не в git
        from utils.pochta_token import load
        token = load().get('token')
    if token:
        return _api(track, token)
    return _soap(track, login, password) if login and password else _web(track)


def dates(ops):
    """(принято, вручено) — даты 'YYYY-MM-DD' или ''."""
    got = [d for k, d, _ in ops if k == 2]
    sent = [d for k, d, _ in ops if k == 1]
    return (min(sent) if sent else ''), (min(got) if got else '')


FAIL = r'(?i)неудачн\w*\s+попытк'  # 8.12: «Неудачная попытка вручения» → заказчику автоматически письмо (handlers/admin/track_fail)
FAILS = []  # (строка календаря, заказчик, трек, статус)
OFFERS = []  # 7.12: письмо «в пути» (первый статус на почте) → предложить отправить трек заказчику (utils/scheduler)
ARRIVES = []  # 16.12 (Евгений: «бот отправлял Мирончуку, что письма прибыли в отделение?»): письмо ждёт в отделении → заказчику письмо само
ARRIVE = r'(?i)(прибыло\s+в\s+место\s+вручения|ожидает\s+адресата)'  # 16.12: без «вручение разрешено» — оно может прийти раньше, чем письмо в отделении


def take_fails():
    out, FAILS[:] = list(FAILS), []
    return out


def take_offers():
    out, OFFERS[:] = list(OFFERS), []
    return out


def take_arrives():
    out, ARRIVES[:] = list(ARRIVES), []
    return out


def check():
    """→ строки для админа: что вручено. Смотрим строки календаря с треком (14 цифр) и пустым G."""
    from gs import pay_calendar
    rows = pay_calendar._ws().get_all_values()
    out = []
    for i in range(pay_calendar.FIRST - 1, len(rows)):
        r = rows[i] + [''] * 14
        track = re.sub(r'\D', '', r[12])
        if len(track) != 14 or str(r[6]).strip():
            continue
        try:
            ops = history(track)
            sent, got = dates(ops)
        except Exception as e:
            code = getattr(getattr(e, 'response', None), 'status_code', None)
            if code and code >= 500:  # 7.12: Почта России отвечает 500 на треки писем «Почта Бизнес» (802…/800…) — её сбой
                logging.warning('Почта России: трек %s — сервис трекинга ответил %s (повторю в следующий раз)', track, code)
            else:
                logging.exception('Почта России: трек %s', track)
            continue
        try:  # 7.12: статус письма изменился — сообщаем («Прибыло в место вручения», «Неудачная попытка вручения»…)
            from utils import bank_store
            last = ops[-1][2] if ops else ''
            seen = bank_store.load('post_status')
            if last and seen.get(track) != last:
                seen[track] = last
                bank_store.save('post_status', seen)
                is_arrive = bool(re.search(ARRIVE, last))
                arrived = bank_store.load('track_arrive')
                first_arrive = is_arrive and track not in arrived and not got
                if first_arrive:  # 16.12: письмо ждёт в отделении → заказчику письмо само (track_arrive.notify)
                    arrived[track] = 'queued'
                    bank_store.save('track_arrive', arrived)
                    ARRIVES.append((i + 1, r[2], track, last))
                elif is_arrive:  # уже сообщали о прибытии — админу второй раз не пишем
                    pass
                else:
                    offered = bank_store.load('track_offer')
                    if track not in offered and not got and sent:  # первый статус = письмо принято/в пути (не «присвоен трек») → предложить отправить трек заказчику (один раз)
                        offered[track] = 'asked'
                        bank_store.save('track_offer', offered)
                        OFFERS.append((i + 1, r[2], track, last))
                    else:
                        out.append(f'📮 {r[2]}: письмо (трек {track}) — «{last}».')
                if re.search(FAIL, last) and track not in bank_store.load('track_fail'):  # 8.12: один раз на трек
                    failed = bank_store.load('track_fail')
                    failed[track] = 'queued'
                    bank_store.save('track_fail', failed)
                    FAILS.append((i + 1, r[2], track, last))
        except Exception:
            logging.exception('Почта: статус письма %s', track)
        if sent and not str(r[5]).strip():
            pay_calendar.put(i + 1, 'sent', sent)
        if got:
            pay_calendar.put(i + 1, 'got', got)
            d = datetime.date.fromisoformat(got).strftime('%d.%m.%Y')
            out.append(f'📬 {r[2]}: письмо с документами вручено {d} (трек {track}) — срок оплаты пошёл.')
    return out
