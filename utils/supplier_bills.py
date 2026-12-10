"""Счета поставщиков из почты (Евгений 7.12: «✅ Оплачено / в учёт, напоминать о сроке» и «занести в банк и создать
ПП на подпись»). bank_store 'supplier_bills': {id: {who, sum, due, subject, sender, inn, name, kpp, accountId,
bankCorrAccount, no, date, nds, status: open|to_sign|paid|skip, request_id, url}}. Реквизиты поставщика — из PDF
счёта (utils/requisites) и запоминаются по адресу отправителя ('suppliers') — Билайн/РН-Карт в следующий раз сразу."""
import datetime
import re
from email.utils import parseaddr

from utils import bank_store, company, requisites

KEY = 'supplier_bills'
REQ = ('inn', 'name', 'kpp', 'accountId', 'bankCorrAccount')


def num(s):
    try:
        return float(str(s).replace(' ', '').replace(' ', '').replace(',', '.'))
    except ValueError:
        return 0.0


def parse(text):
    """Из текста счёта: ИНН, название, реквизиты, номер и дата счёта, НДС."""
    inn, name = requisites.company(text)
    out = {'inn': inn, 'name': name, **requisites.parse(text, inn)} if inn else {}
    t = ' '.join((text or '').split())
    if out and not out.get('bankCorrAccount'):  # бланк счёта 1С: к/с подписан «Сч. №», как и р/с
        k = re.search(r'(?<!\d)(301\d{17})(?!\d)', requisites._join_digits(t))
        if k:
            out['bankCorrAccount'] = k.group(1)
    m = re.search(r'(?i)сч[её]т\w*\s*(?:на\s+оплату\s*)?№\s*([\w\-/]+)\s*от\s*(\d{1,2}[.\s]\s?[\wа-я]+[.\s]\s?\d{2,4})', t)
    if m:
        out.update(no=m.group(1), date=m.group(2))
    m = re.search(r'(?i)(?:в\s*т\.?\s*ч\.?\s*)?НДС\s*\(?\s*(?:20|10|5|7)\s*%\)?\D{0,15}?(\d{1,3}(?:[  ]?\d{3})*[.,]\d{2})', t)
    if m:
        out['nds'] = m.group(1).replace(' ', ' ').replace('.', ',')
    return {k: v for k, v in out.items() if v}


def new(letter, info, text):
    """Счёт из письма → id; реквизиты — из текста, недостающие — из запомненных по отправителю."""
    sender = parseaddr(letter.get('from') or '')[1].lower()
    rec = {'who': info.get('who', ''), 'sum': info.get('sum', ''), 'due': info.get('due', ''), 'status': 'open',
           'subject': letter.get('subject', ''), 'sender': sender, 'got': datetime.date.today().isoformat()}
    known = (bank_store.load('suppliers') or {}).get(sender, {})
    rec.update({k: v for k, v in known.items() if k in REQ})
    rec.update(parse(text))
    data = bank_store.load(KEY)
    bid = str(max([int(k) for k in data] + [0]) + 1)
    data[bid] = rec
    bank_store.save(KEY, data)
    remember(bid)
    return bid


def get(bid):
    return (bank_store.load(KEY) or {}).get(str(bid), {})


def put(bid, **kw):
    data = bank_store.load(KEY)
    data.setdefault(str(bid), {}).update(kw)
    bank_store.save(KEY, data)
    return data[str(bid)]


def remember(bid):
    """Реквизиты поставщика — по адресу отправителя (следующий счёт — без вопросов)."""
    rec = get(bid)
    if rec.get('sender') and rec.get('accountId') and rec.get('inn'):
        sup = bank_store.load('suppliers')
        sup[rec['sender']] = {k: rec[k] for k in REQ if rec.get(k)}
        bank_store.save('suppliers', sup)


def missing(rec):
    need = [('inn', 'ИНН'), ('name', 'название'), ('accountId', 'р/с и БИК'), ('sum', 'сумма')]
    return [t for k, t in need if not rec.get(k)]


def purpose(rec):
    base = f'Оплата по счёту № {rec["no"]} от {rec["date"]}' if rec.get('no') else f'Оплата: {rec.get("subject") or rec.get("who")}'
    return base + (f'. В т.ч. НДС {rec["nds"]} руб.' if rec.get('nds') else '. Без НДС')


def lines(rec):
    """8.12 (Евгений: «бот видит счёт — пишет номер, дату и назначение платежа»): строки под заголовком «Счёт к оплате»."""
    head = (f'№ {rec["no"]}' if rec.get('no') else 'номер не нашёл') + (f' от {rec["date"]}' if rec.get('date') else ', дату не нашёл')
    return f'\nСчёт {head}\nНазначение: {purpose(rec)}'


def body(rec, account_id, day=None):
    """Тело POST /payment/v1.0/for-sign (спецификация Точки, PaymentForSignRequestModel)."""
    acc, bic = account_id.split('/')
    to_acc, to_bic = rec['accountId'].split('/')
    data = {'accountCode': acc, 'bankCode': bic, 'counterpartyBankBic': to_bic, 'counterpartyAccountNumber': to_acc,
            'counterpartyName': rec['name'], 'counterpartyINN': rec['inn'], 'counterpartyKPP': rec.get('kpp') or '0',
            'paymentAmount': num(rec['sum']), 'paymentDate': (day or datetime.date.today()).isoformat(),
            'paymentPurpose': purpose(rec)[:210], 'payerINN': company.get('inn')}
    if rec.get('bankCorrAccount'):
        data['counterpartyBankCorrAccount'] = rec['bankCorrAccount']
    return {'Data': data}


def preview(rec):
    acc, bic = (rec.get('accountId') or '/').split('/')
    return (f'🏦 Платёжка на подпись\nКому: {rec.get("name")} (ИНН {rec.get("inn")}' + (f', КПП {rec["kpp"]}' if rec.get('kpp') else '')
            + f')\nСчёт {acc}, БИК {bic}\nСумма: {rec.get("sum")} ₽\nНазначение: {purpose(rec)}'
            + ('' if rec.get('nds') else '\n⚠️ НДС в счёте не нашёл — проверьте назначение в банке перед подписью.'))


def due_soon(today=None):
    """Неоплаченные счета со сроком сегодня/завтра/просроченные → [(id, rec)]."""
    today = today or datetime.date.today()
    out = []
    for bid, rec in (bank_store.load(KEY) or {}).items():
        try:
            d = datetime.datetime.strptime(rec.get('due', ''), '%d.%m.%Y').date()
        except ValueError:
            continue
        if rec.get('status') in ('open', 'to_sign') and d <= today + datetime.timedelta(days=1):
            out.append((bid, rec))
    return out
