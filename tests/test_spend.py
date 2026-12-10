"""Расходы по р/с: статьи по правилам, вопрос по непонятным, ответ → правило, лист машины. python tests/test_spend.py"""
import datetime
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, spend, spend_rules, tochka  # noqa: E402
from gs import spend_sheet, expenses  # noqa: E402

bank_store.BASE = tempfile.mkdtemp()
sheet, car_rows = {}, []
spend_sheet.add_many = lambda rows: [sheet.setdefault(r['id'], 10 + i) for i, r in enumerate(rows)]
spend_sheet.set_cat = lambda row, cat, car='': sheet.__setitem__(('cat', row), (cat, car))
spend_sheet.car_sheet = lambda car: None
expenses.add_expense = lambda car, name, amount, supplier, today=None: car_rows.append((car, name, amount, supplier, today))

raw = [{'creditDebitIndicator': 'Debit', 'status': 'Booked', 'transactionId': i, 'paymentId': i,
        'documentProcessDate': d, 'Amount': {'amount': a}, 'CreditorParty': {'inn': inn, 'name': name},
        'description': p} for i, (d, a, inn, name, p) in enumerate([
            ('2026-11-03', 5000, '7708', 'ООО "ЛУКОЙЛ-Интер-Кард"', 'Оплата топлива по договору'),
            ('2026-11-05', 10906, '7826019311', 'ООО "БалтКам"', 'Оплата по счёту 123 бампер Валдай'),
            ('2026-11-06', 1200, '7707', 'ООО Ромашка-Сервис', 'Оплата по счёту 15'),
            ('2026-11-07', 3000, '', 'УФК по г. Санкт-Петербургу', 'Единый налоговый платёж')])]
raw.append({**raw[0], 'creditDebitIndicator': 'Credit'})
txs = tochka.outgoing(raw)
assert len(txs) == 4 and txs[1]['inn'] == '7826019311'
assert spend.process(txs) == 4 and spend.process(txs) == 0  # повтор не пишется
recs = sorted(bank_store.load('spend').values(), key=lambda r: r['n'])
assert [(r['cat'], r['ask']) for r in recs] == [('Топливо', False), ('Запчасти', True), ('', True), ('Налоги', False)], recs
assert car_rows == []  # запчасти — сначала спросить машину
r = spend.answer(2, None, 'М277НО198')
assert r['car'] == 'М277НО198' and not r['ask'] and car_rows[0][:4] == ('М277НО198', 'Оплата по счёту 123 бампер Валдай', 10906.0, 'ООО "БалтКам"')
assert car_rows[0][4] == datetime.date(2026, 11, 5)
spend.answer(3, 'Связь, сервисы')
assert spend_rules.guess({'inn': '7707', 'name': 'x'}) == ('Связь, сервисы', '')  # запомнил получателя
assert spend_rules.guess({'inn': '7826019311'}) == ('Запчасти', '')  # машину спросит каждый раз
t = spend.yesterday_text(datetime.date(2026, 11, 4))
assert t == '💸 Вчера списано: 5 000 ₽ (топливо 5 000)', t
# 30.11: покупки картой — по терминалу; переводы в фонды и снятие — не расход
card = {'name': 'ООО "Банк Точка"', 'inn': '9721194461', 'purpose': 'Покупка товара(Терминал:RNAZK 424 BUGRY,SHOSSEINAIA, 56'}
assert spend_rules.guess(card)[0] == 'Топливо'
assert spend_rules.guess({**card, 'purpose': 'Покупка товара(Терминал:POSTRUS.SERVICE.194355,ul.'})[0] == 'Почта'
assert spend_rules.guess({**card, 'purpose': 'Выдача наличных денег в банкомате(Терминал:VB24'})[0] == 'Наличные (снятие)'
assert spend_rules.guess({'name': 'ООО "АРМАДА"', 'inn': '7802655283', 'purpose': 'Перевод собственных средств в фонд Налоги'})[0] == 'Перевод в фонды/себе'
assert spend_rules.guess({**card, 'purpose': 'Покупка товара(Терминал:11132 IKEYA,KM KOLA'})[0] is None
assert spend_rules.guess({'name': 'ИП НЕЧАЕВ АЛЕКСЕЙ СЕРГЕЕВИЧ', 'inn': '510207541831', 'purpose': 'Платеж по счету № 145'})[0] == 'Перевозчик (субподряд)'
print('OK')
