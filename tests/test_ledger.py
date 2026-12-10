"""10.12 (этап A): бот видит все счета Точки — фонды, пополнения, траты, возвраты, переводы.
Проверяется классификация операций и свод (без сети). Запуск: python tests/test_ledger.py"""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='',
                    FUND_ACCOUNTS={'Услуги для бизнеса': '40702810820000309401/044525104',
                                   'Налоги': '40702810520000144775/044525104',
                                   'Фонд ЗП': '40702810820000087875/044525104'})
sys.modules['config'] = cfg
import gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from utils import ledger

MAIN = '40702810420000043837/044525104'
SERV = '40702810820000309401/044525104'
FUND = 'Услуги для бизнеса'


def tx(**kw):
    base = {'creditDebitIndicator': '', 'Amount': {'amount': 0.0}, 'description': ''}
    base.update(kw)
    return base


# 1. счёт фонда: пополнение, трата, возврат
k, _, party, amt = ledger.classify(SERV, FUND, tx(creditDebitIndicator='Credit', Amount={'amount': 1620.0},
                                                  description='Перевод собственных средств в фонд Услуги для бизнеса',
                                                  DebtorParty={'name': 'ООО "АРМАДА"'}))
assert (k, amt) == (ledger.TOPUP, 1620.0), (k, amt)
k, _, party, _ = ledger.classify(SERV, FUND, tx(creditDebitIndicator='Debit', Amount={'amount': 2250.0},
                                                description='Оплата по счёту',
                                                CreditorParty={'name': 'ООО "АТИ-Медиа"'}))
assert k == ledger.SPEND and 'АТИ' in party, (k, party)
k, _, _, _ = ledger.classify(SERV, FUND, tx(creditDebitIndicator='Debit', Amount={'amount': 3000.0},
                                            description='Перевод собственных средств',
                                            CreditorParty={'name': 'ООО "АРМАДА"'}))
assert k == ledger.RETURN, k

# 2. основной счёт: поступление от заказчика, перевод в фонд, перевод себе, списание поставщику
k, _, _, amt = ledger.classify(MAIN, 'Основной', tx(creditDebitIndicator='Credit', Amount={'amount': 9000.0},
                                                    DebtorParty={'name': 'ООО ПКФ «Метпром-Урал»'}))
assert (k, amt) == (ledger.INCOME, 9000.0), (k, amt)
k, target, _, amt = ledger.classify(MAIN, 'Основной',
                                    tx(creditDebitIndicator='Debit', Amount={'amount': 540.0},
                                       description='Перевод собственных средств в фонд Фонд ЗП с операции на сумму 9 000 RUB'))
assert (k, target, amt) == (ledger.TRANSFER_IN, 'фонд зп', 540.0), (k, target, amt)
k, _, _, _ = ledger.classify(MAIN, 'Основной', tx(creditDebitIndicator='Debit', Amount={'amount': 800.0},
                                                  description='Перевод собственных средств',
                                                  CreditorParty={'name': 'ООО "АРМАДА"'}))
assert k == ledger.TRANSFER_SELF, k
k, _, party, _ = ledger.classify(MAIN, 'Основной', tx(creditDebitIndicator='Debit', Amount={'amount': 16239.0},
                                                      CreditorParty={'name': 'ООО "СЗУК"'}))
assert k == ledger.PAYMENT and 'СЗУК' in party, (k, party)

# 3. свод по фондам и основному
rows = [
    {'fund': FUND, 'kind': ledger.TOPUP, 'amount': 1620.0, 'target': '', 'party': '', 'purpose': '', 'date': '2026-12-10'},
    {'fund': FUND, 'kind': ledger.SPEND, 'amount': 2250.0, 'target': '', 'party': '', 'purpose': '', 'date': '2026-12-10'},
    {'fund': FUND, 'kind': ledger.RETURN, 'amount': 500.0, 'target': '', 'party': '', 'purpose': '', 'date': '2026-12-10'},
    {'fund': 'Основной', 'kind': ledger.INCOME, 'amount': 9000.0, 'target': '', 'party': '', 'purpose': '', 'date': '2026-12-10'},
    {'fund': 'Основной', 'kind': ledger.TRANSFER_IN, 'amount': 540.0, 'target': 'фонд зп', 'party': '', 'purpose': '', 'date': '2026-12-10'},
]
per = ledger.summary(rows)
assert per[FUND]['topup'] == 1620.0 and per[FUND]['spent'] == 2250.0 and per[FUND]['returned'] == 500.0, per
assert per['Основной']['in'] == 9000.0 and per['Основной']['to_funds'] == 540.0, per

# 4. текст для бота (счета подменяем — без сети)
ledger.balances = lambda: [(FUND, 8773.32), ('Налоги', 11168.4), ('Основной', 10887.16)]
ledger.flows = lambda start=None, end=None: rows
txt = ledger.text('2026-12-01', '2026-12-10')
assert 'Фонды Точки' in txt and '8 773,32' in txt and 'Всего на счетах: 30 828,88' in txt, txt
assert '+1 620 / −2 250 / возврат 500' in txt, txt
assert 'Основной: поступило 9 000' in txt, txt

print('OK test_ledger')
