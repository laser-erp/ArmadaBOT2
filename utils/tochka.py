"""API банка Точка (Евгений 25.11: «бот подключается сам»; выписка, счета, акты).

Документация: developers.tochka.com, спецификация enter.tochka.com/doc/openapi/swagger.json.
Ключ — JWT из интернет-банка («Сервисы» → «Интеграции и API»), лежит только на сервере: config.TOCHKA_JWT.
Сертификат Точки выдан Минцифры («Russian Trusted Root CA») — проверяем по нему (deploy/ca), проверку НЕ отключаем.
Деньги бот не трогает: выписка, остаток, счета и акты (разрешения ReadStatements, ReadBalances, ManageInvoiceData).
7.12: платёжка поставщику — только ЧЕРНОВИК на подпись (CreatePaymentForSign): подписывает и отправляет Евгений в банке.
"""
import os
import time

import requests

import config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = getattr(config, 'TOCHKA_BASE', 'https://enter.tochka.com/uapi')
OB = '/open-banking/v1.0'


class NoToken(Exception):
    pass


TOKEN_FILE = os.path.join(ROOT, 'files', 'tochka_jwt.txt')  # 7.12: новый ключ — командой /tochka_token (не в git)


def token():
    try:
        with open(TOKEN_FILE, encoding='utf-8') as f:
            t = f.read().strip()
        if t:
            return t
    except OSError:
        pass
    return getattr(config, 'TOCHKA_JWT', '')


def save_token(t):
    os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
    with open(TOKEN_FILE, 'w', encoding='utf-8') as f:
        f.write(t.strip())
    os.chmod(TOKEN_FILE, 0o600)


def enabled():
    return bool(token())


def _ca():
    """certifi + сертификаты Минцифры одним файлом (files/tochka_ca.pem)."""
    import certifi
    out = os.path.join(ROOT, 'files', 'tochka_ca.pem')
    if not os.path.exists(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        parts = [open(certifi.where(), encoding='utf-8').read()]
        for name in ('russian_trusted_root_ca.pem', 'russian_trusted_sub_ca.pem'):
            # выкладка копирует только .py — сертификаты берём из клона кода (/root/armada-bot-src), если здесь нет
            path = next(p for p in (os.path.join(ROOT, 'deploy', 'ca', name),
                                    os.path.join('/root/armada-bot-src', 'deploy', 'ca', name)) if os.path.exists(p))
            parts.append(open(path, encoding='utf-8').read())
        with open(out, 'w', encoding='utf-8') as f:
            f.write('\n'.join(parts))
    return out


def _call(method, path, json=None, raw=False):
    if not enabled():
        raise NoToken('нет ключа Точки (config.TOCHKA_JWT)')
    r = requests.request(method, BASE + path, json=json, timeout=30, verify=_ca(),
                         headers={'Authorization': f'Bearer {token()}', 'Accept': 'application/json'})
    r.raise_for_status()
    return r.content if raw else r.json()


def account():
    """(accountId, customerCode) первого рублёвого расчётного счёта компании."""
    accs = _call('GET', f'{OB}/accounts')['Data']['Account']
    cust = _call('GET', f'{OB}/customers')['Data']['Customer']
    code = next((c['customerCode'] for c in cust if c.get('customerType') == 'Business'), cust[0]['customerCode'])
    acc = next((a for a in accs if a.get('customerCode') == code and a.get('currency') == 'RUB'), accs[0])
    return acc['accountId'], code


def balance(account_id):
    from urllib.parse import quote
    data = _call('GET', f'{OB}/accounts/{quote(account_id, safe="")}/balances')['Data']['Balance']
    return next((b['Amount']['amount'] for b in data if b.get('type') in ('ClosingAvailable', 'Expected')),
                data[0]['Amount']['amount'] if data else None)


def statement(account_id, start, end, wait=90, pending=None):
    """Операции за период (даты 'YYYY-MM-DD'). Выписка готовится асинхронно — ждём статус Ready.
    1.12: с 30.11 13:08 банк не успевал за 40 с — проверка оплат падала каждый час, оплаты не шли в календарь.
    Теперь ждём 90 с, а не готовую выписку не бросаем: pending (dict из состояния бота) запоминает её номер,
    и в следующий раз бот сначала забирает её, а не заказывает новую."""
    from urllib.parse import quote
    pending = pending if pending is not None else {}
    sid = pending.get('sid') if (pending.get('start'), pending.get('end')) == (start, end) else None
    if not sid:
        body = {'Data': {'Statement': {'accountId': account_id, 'startDateTime': start, 'endDateTime': end}}}
        sid = _call('POST', f'{OB}/statements', json=body)['Data']['Statement']['statementId']
        pending.update(sid=sid, start=start, end=end)
    for _ in range(wait // 3):
        st = _call('GET', f'{OB}/accounts/{quote(account_id, safe="")}/statements/{sid}')['Data']['Statement'][0]
        if st['status'] == 'Ready':
            pending.clear()
            return st.get('Transaction', [])
        if st['status'] == 'Error':
            pending.clear()
            raise RuntimeError('Точка: ошибка формирования выписки')
        time.sleep(3)
    raise TimeoutError('Точка: выписка не готова (заберу в следующую проверку)')


def incoming(transactions):
    """Поступления: [{id, date, amount, inn, name, purpose}]."""
    out = []
    for t in transactions:
        if t.get('creditDebitIndicator') != 'Credit' or t.get('status') != 'Booked':
            continue
        p = t.get('DebtorParty') or {}
        out.append({'id': f'{t.get("transactionId")}|{t.get("paymentId")}|{t.get("documentProcessDate")}',
                    'date': t.get('documentProcessDate'), 'amount': t['Amount']['amount'],
                    'inn': p.get('inn') or '', 'name': p.get('name') or '', 'purpose': t.get('description') or ''})
    return out


DEPOSIT = r'(?i)внесение через банкомат|внесение наличных|пополнение через банкомат'


def deposits(transactions):
    """Внесение наличных на счёт через банкомат (Евгений 8.12: 10 000 + 1 000 «никак не отобразилось»): [{id, date, amount, …}]."""
    import re
    return [t for t in incoming(transactions) if re.search(DEPOSIT, t.get('purpose') or '')]


def outgoing(transactions):
    """Списания (30.11, Евгений: «по расчётному счёту бот будет вести учёт расходов?» → «Да, с 1.11»):
    [{id, date, amount, inn, name, purpose}] — получатель из CreditorParty."""
    out = []
    for t in transactions:
        if t.get('creditDebitIndicator') != 'Debit' or t.get('status') != 'Booked':
            continue
        p = t.get('CreditorParty') or {}
        out.append({'id': f'{t.get("transactionId")}|{t.get("paymentId")}|{t.get("documentProcessDate")}',
                    'date': t.get('documentProcessDate'), 'amount': t['Amount']['amount'],
                    'inn': p.get('inn') or '', 'name': p.get('name') or '', 'purpose': t.get('description') or ''})
    return out


def _doc(kind, account_id, code, side, content, parent=None):
    body = {'Data': {'accountId': account_id, 'customerCode': code, 'SecondSide': side, 'Content': content}}
    if parent:  # акт к счёту — связан с ним в «Документообороте»
        body['Data']['documentId'] = parent
    path = '/invoice/v1.0/bills' if kind == 'bill' else '/invoice/v1.0/closing-documents'
    return _call('POST', path, json=body)['Data']['documentId']


def create_bill(account_id, code, side, invoice):
    return _doc('bill', account_id, code, side, {'Invoice': invoice})


def create_act(account_id, code, side, act, parent=None):
    return _doc('act', account_id, code, side, {'Act': act}, parent)


def pdf(kind, code, doc_id):
    part = 'bills' if kind == 'bill' else 'closing-documents'
    return _call('GET', f'/invoice/v1.0/{part}/{code}/{doc_id}/file', raw=True)


def email(kind, code, doc_id, address):
    part = 'bills' if kind == 'bill' else 'closing-documents'
    return _call('POST', f'/invoice/v1.0/{part}/{code}/{doc_id}/email', json={'Data': {'email': address}})


def bill_status(code, doc_id):
    """payment_waiting / payment_paid / payment_expired."""
    return _call('GET', f'/invoice/v1.0/bills/{code}/{doc_id}/payment-status')['Data']['paymentStatus']


def for_sign(body):
    """Черновик платёжки в интернет-банке (POST /payment/v1.0/for-sign) → (requestId, redirectURL для подписи)."""
    d = _call('POST', '/payment/v1.0/for-sign', json=body)['Data']
    return d['requestId'], d.get('redirectURL', '')


def pay_status(request_id):
    return _call('GET', f'/payment/v1.0/status/{request_id}')['Data'].get('status')
