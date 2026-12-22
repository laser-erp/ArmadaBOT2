"""Счета поставщиков из почты (Евгений 7.12: «✅ Оплачено / в учёт, напоминать о сроке» и «занести в банк и создать
ПП на подпись»). bank_store 'supplier_bills': {id: {who, sum, due, subject, sender, inn, name, kpp, accountId,
bankCorrAccount, no, date, nds, status: open|to_sign|paid|skip, request_id, url}}. Реквизиты поставщика — из PDF
счёта (utils/requisites) и запоминаются по адресу отправителя ('suppliers') — Билайн/РН-Карт в следующий раз сразу."""
import datetime
import os
import re
from email.utils import parseaddr

from utils import bank_store, company, requisites, supplier_bill_dup as bill_dup, supplier_bill_purpose as bp

KEY = 'supplier_bills'
REQ = ('inn', 'name', 'kpp', 'accountId', 'bankCorrAccount')


def num(s):
    try:
        return float(str(s).replace(' ', '').replace(' ', '').replace(',', '.'))
    except ValueError:
        return 0.0


def _sum(text):
    """Сумма к оплате из счёта: «Всего к оплате: 7 258,88», иначе «Итого: …», иначе «на сумму …».
    10.12: раньше сумма не извлекалась вовсе — платёжка просила данные, хотя сумма в счёте есть."""
    t = ' '.join((text or '').split())
    for pat in (r'(?i)всего\s+к\s+оплате\s*:?\s*([\d ]+[.,]\d{2})',
                r'(?i)\bитого\s*(?:к\s+оплате|без\s+ндс)?\s*:?\s*(?:без\s+ндс\s*)?([\d ]+[.,]\d{2})',
                r'(?i)\bна\s+сумму\s*:?\s*([\d ]+[.,]\d{2})'):
        m = re.search(pat, t)
        if m:
            return m.group(1).strip()
    return ''


ORG = (r'((?:ООО|ИП|АО|ПАО|ЗАО|ОАО)\s*[«"][^»"]{2,60}[»"]|'
       r'(?:ООО|ИП|АО|ПАО|ЗАО|ОАО)\s+[А-ЯЁA-Z][^»,;:()\n]{2,59})')


def _org(text):
    """Название поставщика из блоков «Поставщик (Исполнитель)» / «Получатель».
    10.12: в 1С-счёте выше стоит банк — бот брал его («АО "КАБ "») вместо поставщика."""
    t = ' '.join((text or '').split())
    m = re.search(r'(?i)(?:поставщик|получатель)\s*(?:\([^)]*\))?\s*:?\s*' + ORG, t)
    if not m:
        return ''
    return ' '.join(m.group(1).split()).strip(' ,.:')[:120]


def _nds(text):
    """НДС из счёта: «В том числе НДС: 1 294,30», «В том числе НДС (22%): 540,98», «НДС 22%: 540,98»
    (16.12: у ЗСД НДС 22% стоял с процентом в скобках — не находился, и бот писал «НДС не нашёл»)."""
    t = ' '.join((text or '').split())
    m = re.search(r'(?i)(?:в\s*том\s+числе\s+)?НДС\s*(?:\(?\s*\d{1,2}\s*%\s*\)?)?\s*:?\s*([\d ]+[.,]\d{2})', t)
    return m.group(1).strip() if m else ''


def _bank(text):
    """Название банка: в бланке 1С оно напечатано строкой ВЫШЕ «БИК» (колонтитул повёрнут),
    а «Банк получателя» — подпись колонки, не название (10.12: бот писал «Банк получателя»)."""
    lines = [l.strip() for l in (text or '').splitlines()]
    for i, line in enumerate(lines):
        if re.fullmatch(r'(?i)БИК', line):
            for j in range(i - 1, max(-1, i - 4), -1):
                cand = lines[j].strip(' ,.:')
                if not cand or re.fullmatch(r'(?i)банк(?:\s+получателя)?', cand):
                    continue
                if re.search(r'(?i)банк|АО|ООО|ПАО|АКБ|КАБ|КБ', cand) and not re.search(r'(?i)ИНН|КПП|Сч\.|БИК', cand):
                    return cand[:160]
    return ''


def parse(text):
    """Из текста счёта: ИНН, название, реквизиты, номер и дата счёта, НДС, сумма, банк."""
    inn, name = requisites.company(text)
    out = {**({'inn': inn, 'name': name, **requisites.parse(text, inn)} if inn else {}), **({'nds': 'Без НДС'} if re.search(r'(?i)\bбез\s+ндс\b', text or '') else {})}
    t = ' '.join((text or '').split())
    if out and not out.get('bankCorrAccount'):  # бланк счёта 1С: к/с подписан «Сч. №», как и р/с
        k = re.search(r'(?<!\d)(301\d{17})(?!\d)', requisites._join_digits(t))
        if k:
            out['bankCorrAccount'] = k.group(1)
    m = re.search(r'(?i)сч[её]т\w*(?:\s*[-–]\s*оферт\w*)?\s*(?:на\s+оплату\s*)?№\s*([\w\-/]+)\s*от\s*(\d{1,2}[.\s]\s?[\wа-я]+[.\s]\s?\d{2,4})', t)
    if m:
        out.update(no=m.group(1), date=m.group(2))
    m = re.search(r'(?i)(?:в\s*т\.?\s*ч\.?\s*)?НДС\s*\(?\s*(?:20|10|5|7)\s*%\)?\D{0,15}?(\d{1,3}(?:[  ]?\d{3})*[.,]\d{2})', t)
    if m:
        out['nds'] = m.group(1).replace(' ', ' ').replace('.', ',')
    s = _sum(text)  # 10.12: сумма — из «Всего к оплате» (раньше не бралась)
    if s:
        out['sum'] = s
    if not out.get('nds'):
        n = _nds(text)  # 10.12: «В том числе НДС: …» без процента
        if n:
            out['nds'] = n.replace('.', ',')  # 16.12: ЗСД «540.98» → «540,98» (как остальные суммы)
    w = bp.what(text)  # 11.12: за что счёт — из «Назначение платежа» или таблицы услуг
    if w:
        out['what'] = w
    org = _org(text)  # 10.12: поставщик — из блока «Поставщик/Получатель», не банк
    if org:
        out['name'] = org
    if not out.get('bankName') or re.fullmatch(r'(?i)банк(?:\s+получателя)?', out.get('bankName') or ''):
        b = _bank(text)
        if b:
            out['bankName'] = b
    return {k: v for k, v in out.items() if v}


BILLS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'files', 'bills')


def save_files(bid, files):
    """16.12 (Евгений: «где счёт прикреплённый файлом для просмотра?»): копируем вложения счёта из письма
    в files/bills/ и пишем в запись (файл остаётся после разбора письма) — потом счёт можно открыть из
    «Платёжки на подпись» и переслать. → [{name, path}] (не заменяет уже сохранённые, если новых нет)."""
    out = []
    for name, path in (files or []):
        if not path or not os.path.exists(path):
            continue
        safe = re.sub(r'[^\w.\-]+', '_', str(name or 'file'))[-80:]
        dst = os.path.join(BILLS_DIR, f'{bid}_{safe}')
        try:
            os.makedirs(BILLS_DIR, exist_ok=True)
            import shutil
            shutil.copyfile(path, dst)
        except Exception:
            continue
        out.append({'name': str(name or 'счёт.pdf'), 'path': dst})
    if out:
        data = bank_store.load(KEY)
        rec = data.get(str(bid)) or {}
        rec['files'] = out
        data[str(bid)] = rec
        bank_store.save(KEY, data)
    return out


def new(letter, info, text):
    """Счёт из письма → id; реквизиты — из текста, недостающие — из запомненных по отправителю.
    11.12: повторное письмо по тому же счёту дополняет старую запись (раньше плодило пустой дубль),
    уведомление без суммы и номера счётом не считается (→ None)."""
    sender = parseaddr(letter.get('from') or '')[1].lower()
    rec = {'who': info.get('who', ''), 'sum': info.get('sum', ''), 'due': info.get('due', ''), 'status': 'open',
           'subject': letter.get('subject', ''), 'sender': sender, 'got': datetime.date.today().isoformat()}
    known = (bank_store.load('suppliers') or {}).get(sender, {})
    rec.update({k: v for k, v in known.items() if k in REQ})
    rec.update(parse(text))
    if not (rec.get('sum') or rec.get('no')):
        return None
    data = bank_store.load(KEY)
    dup = bill_dup.find(data, rec)
    if dup:  # тот же счёт уже есть — дополняем, второй не заводим
        bill_dup.merge(data[dup], rec)
        bank_store.save(KEY, data)
        save_files(dup, letter.get('files'))
        remember(dup)
        return dup
    bid = str(max([int(k) for k in data] + [0]) + 1)
    data[bid] = rec
    bank_store.save(KEY, data)
    save_files(bid, letter.get('files'))  # 16.12: файл счёта — в files/bills/, чтобы открыть позже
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
    """Назначение для банка (11.12: с номером, датой и предметом из самого счёта)."""
    return bp.purpose(rec)


def lines(rec):
    """8.12 (Евгений: «бот видит счёт — пишет номер, дату и назначение платежа»): строки под заголовком «Счёт к оплате»."""
    head = (f'№ {rec["no"]}' if rec.get('no') else 'номер не нашёл') + (f' от {rec["date"]}' if rec.get('date') else ', дату не нашёл')
    return f'\nСчёт {head}\nНазначение: {purpose(rec)}'


def body(rec, account_id, day=None):
    """Тело POST /payment/v1.0/for-sign (спецификация Точки, PaymentForSignRequestModel)."""
    acc, bic = account_id.split('/')
    to_acc, to_bic = rec['accountId'].split('/')
    data = {'accountCode': acc, 'bankCode': bic, 'counterpartyBankBic': to_bic, 'counterpartyAccountNumber': to_acc,
            'counterpartyName': re.sub(r'[«»"“”„\',]', '', rec['name'] or '').replace('  ', ' ').strip(), 'counterpartyINN': rec['inn'], 'counterpartyKPP': rec.get('kpp') or '0',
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
