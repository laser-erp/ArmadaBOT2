"""Банк Точка без сети: счёт/акт из заявки (до рейса), срок, строка услуги, оплаты по выписке и статусу счёта,
сводка. Запуск: python tests/test_bank.py"""
import asyncio
import contextvars
import datetime
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='',
                    TOCHKA_JWT='test.jwt')
sys.modules['config'] = cfg
import gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import zayavka_store as store, bank_store, bot_settings
store.BASE = tempfile.mkdtemp(); bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None  # без фоновой записи в таблицу (тест без сети)
from utils import pay_cal; pay_cal.push = lambda *a, **k: None  # 26.11: и без календаря
bank_store.refresh_client = lambda inn, name='': bank_store.client(inn)
bot_settings.PATH = os.path.join(tempfile.mkdtemp(), 's.json')
from utils import tochka, bank_docs, act_text
from utils import armada_pay_rows as APR, armada_pay_write as APW


def _arm():
    out = []
    for k, d in (bank_store.load('docs') or {}).items():
        if not d.get('bill'):
            continue
        paid = d.get('status') == 'paid'
        amt = int(round(float(d.get('amount') or 0) * 100))
        out.append({'externalKey': f'bot:bill:{d.get("bill_no")}', 'externalInvoiceNo': str(d.get('bill_no') or ''),
                    'externalInvoiceId': d.get('bill'), 'customerName': d.get('name') or '', 'amountKop': amt,
                    'remainingKop': 0 if paid else amt, 'paymentState': 'paid' if paid else 'unpaid',
                    'isOpen': not paid, 'statusLabel': 'Оплачено' if paid else 'Срок идёт',
                    'dueDate': d.get('due') or '', 'payments': [],
                    'legacy': {'trackId': str(d.get('track_id') or '')}})
    return out


APR.raw_rows = _arm
APR.rows = lambda: [[''] * 19 for _ in range(7)] + [APR.to_row(r) for r in _arm()]


def _mark(key, amount_kop=None, paid_at=None, comment='', external_id=None, how=None):
    r = next((x for x in _arm() if APR.key_of(x) == key), None)
    if not r:
        return {'ok': False}
    if r['paymentState'] == 'paid':
        return {'ok': True, 'idempotent': True}
    for dk, dd in (bank_store.load('docs') or {}).items():
        if dd.get('bill') and str(dd.get('bill_no') or '') == str(r.get('externalInvoiceNo')):
            bank_store.save_doc(dk, status='paid', paid=paid_at, paid_at=paid_at, paid_by=how or 'тест')
    return {'ok': True, 'idempotent': False}


APW.mark_paid = _mark
APW.set_promised = lambda *a, **k: []

CALLS = []
tochka.account = lambda: ('40702810/044525104', 'C1')
tochka.create_bill = lambda acc, code, side, bill: CALLS.append(('bill', side, bill)) or 'B-1'
tochka.create_act = lambda acc, code, side, act, parent=None: CALLS.append(('act', side, act, parent)) or 'A-1'
tochka.pdf = lambda kind, code, doc: b'%PDF-1.4 test'
STATUS = {'B-1': 'payment_waiting'}
tochka.bill_status = lambda code, doc: STATUS[doc]
TX = []
tochka.statement = lambda acc, a, b, pending=None: TX

# заявка Лунева: ещё до рейса (предоплата) — заказа нет
TEXT = ('ДОГОВОР-ЗАЯВКА №24.11/1 от 24.11.2026\nДата и время выгрузки 25.11.2026\n'
        'Сроки и условия оплаты По оригиналам транспортных накладных 5-7 б.д.')
zid = store.new()
store.save(zid, text=TEXT, rider_name='Наволоцкий Е.Н.', fields={
    'date': '25.11.2026', 'time': '09:15', 'load': 'Волго-Донской пр., д.1', 'unload': 'Ольгинская дорога д.3/20с1',
    'customer': 'ИП Лунев Алексей Владимирович', 'inn': '761002429796', 'price': 8000, 'nds': 'без НДС', 'car': 'М277НО198'})
info = bank_docs.gather(zid)
line = bank_docs.text_line(info)
assert line == ('Транспортные услуги бортовым автомобилем по маршруту: Волго-Донской пр., д.1 → Ольгинская дорога д.3/20с1, '
                'дата загрузки 25.11.2026, дата выгрузки 25.11.2026, а/м М277НО198, вод. Наволоцкий Е.Н., '
                'Договор-заявка №24.11/1 от 24.11.2026'), line
assert 'по оригиналам' in info['hint'].lower(), info['hint']
bot_settings.save(bodies={'М277НО198': 'Тент'})
assert 'услуги тентованным автомобилем по' in bank_docs.text_line(bank_docs.gather(zid))
bot_settings.save(bodies={})
doc = bank_docs.create(zid, 'both', '7')
kind, side, bill = CALLS[0]
assert side == {'taxCode': '761002429796', 'type': 'ip', 'secondSideName': 'ИП Лунев Алексей Владимирович'}, side
p = bill['Positions'][0]
assert p['ndsKind'] == 'without_nds' and p['quantity'] == 1 and p['unitCode'] == 'услуга.' and p['price'] == 8000.0
assert bill['paymentExpiryDate'] == act_text.due_date('7', datetime.date.today()).isoformat()
assert CALLS[1][0] == 'act' and CALLS[1][3] == 'B-1', CALLS[1]
assert doc['bill'] == 'B-1' and doc['act'] == 'A-1' and doc['status'] == 'waiting'
assert bank_store.client('761002429796')['term'] == '7'
assert act_text.zayavka_no('ДОГОВОР-ЗАЯВКА на разовую перевозку от «_24 » _11___2026__г.') == ('Б/Н', '24.11.2026')
assert act_text.line('A → B', '', '', '', '', number='Б/Н', number_date='24.11.2026').endswith('Договор-заявка Б/Н от 24.11.2026')
assert act_text.due_date('5', datetime.date(2026, 11, 27)) == datetime.date(2026, 12, 4)  # пт + 5 раб. = пт
assert act_text.due_date('0', datetime.date.today()) is None

# оплаты
from handlers.admin import bank_jobs
TX[:] = [{'transactionId': 'old', 'paymentId': 'p', 'creditDebitIndicator': 'Credit', 'status': 'Booked',
          'documentProcessDate': '2026-11-24', 'description': 'старое', 'Amount': {'amount': 1},
          'DebtorParty': {'inn': '1', 'name': 'X'}}]
assert bank_jobs.check() == []  # первый запуск — только запомнили
TX.append({'transactionId': 't2', 'paymentId': 'p2', 'creditDebitIndicator': 'Credit', 'status': 'Booked',
           'documentProcessDate': '2026-11-26', 'description': 'Оплата по счёту 77', 'Amount': {'amount': 8000.0},
           'DebtorParty': {'inn': '761002429796', 'name': 'ИП Лунев А.В.'}})
TX.append({'transactionId': 't3', 'paymentId': 'p3', 'creditDebitIndicator': 'Credit', 'status': 'Booked',
           'documentProcessDate': '2026-11-26', 'description': 'аванс', 'Amount': {'amount': 5000.0},
           'DebtorParty': {'inn': '7805412063', 'name': 'ООО АТП-15'}})
TX.append({'transactionId': 't4', 'creditDebitIndicator': 'Debit', 'status': 'Booked', 'Amount': {'amount': 300}})
out = bank_jobs.check()
assert any('Пришло 8 000 ₽ от ИП Лунев' in x and 'оплачен' in x for x in out), out
assert any('Поступление 5 000 ₽ от ООО АТП-15' in x for x in out), out
assert len(out) == 2 and bank_store.doc(zid)['status'] == 'paid', out
assert bank_jobs.check() == []  # повтор — тишина
# счёт без выписки: банк сам отметил оплату
z2 = store.new(); store.save(z2, text='', fields={'customer': 'ООО Ромашка', 'inn': '7801234567', 'price': 1000})
CALLS.clear(); bank_docs.create(z2, 'bill', '0')
assert 'paymentExpiryDate' not in CALLS[0][2] and CALLS[0][1]['type'] == 'company'
STATUS['B-1'] = 'payment_paid'
assert any('Оплачен счёт' in x for x in bank_jobs.check())
# сводка: просрочка
bank_store.save_doc('t99', bill='B-9', bill_no='9', name='ООО Долг', amount=7000, due='2026-01-01', status='waiting')
s = bank_jobs.summary_text(12345.6)
assert 'Остаток на счёте: 12 346 ₽' in s and 'ООО Долг: 7 000 ₽, срок 01.01' in s, s
# 25.11: карточка ИП в таблице Word («Адрес регистрации | …», «БИК | …»)
from utils.requisites import parse, company
card = ('Карточка ИП\nПолное наименование | Индивидуальный предприниматель Лунев Алексей Владимирович\n'
        'Адрес регистрации | 193313, г. Санкт-Петербург, ул. Подвойского, д. 14\nИНН | 761002429796\n'
        'Расчётный счёт | 40802 810 1 0000 1234567\nБанк | АО «ТБанк»\nБИК | 044525974\nКорр. счёт | 30101810145250000974')
assert company(card) == ('761002429796', 'ИП Лунев Алексей Владимирович'), company(card)
r = parse(card, '761002429796')
assert r == {'bankCorrAccount': '30101810145250000974', 'accountId': '40802810100001234567/044525974',
             'bankName': 'АО «ТБанк»', 'legalAddress': '193313, г. Санкт-Петербург, ул. Подвойского, д. 14'}, r
from utils.requisites import contacts
c = contacts('Почтовый адрес | 195067, г.Санкт-Петербург, ул.Маршала Тухачевского д.39 кв.39 (оригиналы)\nИНН | 761002429796\n'
             'Электронный адрес | evro-fura@mail.ru')
assert c == {'email': 'evro-fura@mail.ru', 'post_address': '195067, г.Санкт-Петербург, ул.Маршала Тухачевского д.39 кв.39 (оригиналы)'}, c
from utils import act_text  # 30.11: легковая — без типа кузова
assert act_text.line('A → B', '27.11.2026', '', 'У804РР198', '', 'Легковая').startswith('Транспортные услуги по маршруту: A → B')
assert act_text.line('A → B', '', '', 'X', '', 'Каблук').startswith('Транспортные услуги малотоннажным фургоном по маршруту')
assert act_text.line('A → B', '', '', 'X', '', 'Тент 20 т').startswith('Транспортные услуги Тент 20 т по маршруту')
# 7.12 (Евгений): своё назначение платежа — в счёт и акт вместо автоматического; пусто — как раньше
bank_store.save('purpose', {zid: 'Перевозка груза по заявке 24.11'})
assert bank_docs.text_line(bank_docs.gather(zid)) == 'Перевозка груза по заявке 24.11'
bank_store.save('purpose', {})
assert bank_docs.text_line(bank_docs.gather(zid)).startswith('Транспортные услуги')
print(s); print('OK')
