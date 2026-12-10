"""8.12: внесение наличных в банкомате (10 000 + 1 000, 06.12) — отдельная статья «Внесение наличных», не расход.
Без сети. Запуск: python tests/test_deposits.py"""
import os
import sys
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import tempfile  # noqa: E402
from utils import bank_store, spend_rules as sr, tochka  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()


def tx(i, amount, desc, kind='Credit', inn='9721194461', name='ООО "Банк Точка"'):
    return {'creditDebitIndicator': kind, 'status': 'Booked', 'transactionId': i, 'paymentId': 'p', 'documentProcessDate': '2026-12-06',
            'Amount': {'amount': amount}, 'DebtorParty': {'inn': inn, 'name': name}, 'CreditorParty': {'inn': inn, 'name': name},
            'description': desc}


ATM = 'Внесение через банкомат(Терминал:ATM T-BANK 014406,ST.PETERSBURG,RU,дата операции:06/12/2026 12:35,на сумму:10000.00 RUB,карта 220445******2944)'
stm = [tx('1', 10000.0, ATM), tx('2', 1000.0, ATM.replace('10000', '1000')), tx('3', 8400.0, 'Оплата по счету № 81', inn='7807039055', name='ГЕОТЕХ'),
       tx('4', 34700.0, 'Выдача наличных денег в банкомате(Терминал:VB24...)', 'Debit')]
dep = tochka.deposits(stm)
assert [d['amount'] for d in dep] == [10000.0, 1000.0], dep  # платёж заказчика и снятие — не внесение
assert sr.guess(dep[0]) == ('Подотчёт', '') and 'Внесение наличных' not in sr.CATS  # возврат подотчёта, а не отдельная статья
assert sr.guess(tochka.outgoing(stm)[0])[0] == 'Наличные (снятие)'  # снятие не спутали с внесением
# запись в учёт: внесение — минус в статье «Подотчёт» (выдано 34 700 − возвращено 11 000)
from utils import spend  # noqa: E402
ROWS = []
sys.modules['gs.spend_sheet'] = types.SimpleNamespace(add_many=lambda rows: ROWS.extend(rows) or list(range(2, 2 + len(rows))))
gs_pkg = types.ModuleType('gs')
gs_pkg.spend_sheet = sys.modules['gs.spend_sheet']
sys.modules['gs'] = gs_pkg
assert spend.process(dep + [tochka.outgoing(stm)[0]]) == 3
assert [(r['cat'], r['amount']) for r in ROWS] == [('Подотчёт', -10000.0), ('Подотчёт', -1000.0), ('Наличные (снятие)', 34700.0)], ROWS
print('OK')
