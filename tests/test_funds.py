"""10.12: бот платит с нужного фонда «Точки» (Евгений: «понимать, к какому фонду отнести платёж, и создать
платёжное поручение с нужного фонда»). Точка раскладывает поступления сама (18/6/8 %), бот только выбирает счёт.
Запуск: python tests/test_funds.py"""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='',
                    FUND_ACCOUNTS={
                        'Услуги для бизнеса': '40702810820000309401/044525104',
                        'Налоги': '40702810520000144775/044525104',
                        'Фонд ЗП': '40702810820000087875/044525104',
                    })
sys.modules['config'] = cfg

from utils import funds

SERV = '40702810820000309401/044525104'
TAX = '40702810520000144775/044525104'
ZP = '40702810820000087875/044525104'

# 1. налоги → фонд «Налоги»
for rec in ({'name': 'УФК по г. Санкт-Петербургу', 'who': 'налоги АУСН'},
            {'name': 'МИФНС № 17', 'purpose': 'Единый налоговый платёж'},
            {'name': 'ООО "Ромашка"', 'subject': 'Страховые взносы за ноябрь'}):
    f, a = funds.pick(rec)
    assert (f, a) == ('Налоги', TAX), (rec, f, a)

# 2. зарплата/себе → «Фонд ЗП»
for rec in ({'name': 'Наволоцкий Е.Н.', 'purpose': 'Зарплата за ноябрь'},
            {'name': 'Иванов И.И.', 'purpose': 'Выплата сотруднику'},
            {'name': 'Подотчёт', 'subject': 'подотчет'}.copy() | {'who': 'подотчёт водителю'}):
    f, a = funds.pick(rec)
    assert (f, a) == ('Фонд ЗП', ZP), (rec, f, a)

# 3. поставщики → «Услуги для бизнеса» (аренда, связь, топливо, почта, реклама)
for rec in ({'name': 'ООО "СЗУК"', 'subject': 'Документы для АРМАДЫ', 'who': 'Аренда офиса'},
            {'name': 'Билайн', 'purpose': 'Услуги связи'},
            {'name': 'АО "ТБанк"', 'purpose': 'Комиссия'},
            {'name': 'ООО "АТИ-Медиа"', 'purpose': 'Доступ к базе'}):
    f, a = funds.pick(rec)
    assert (f, a) == ('Услуги для бизнеса', SERV), (rec, f, a)

# 4. счёт фонда подставляется в тело платёжки
from utils import supplier_bills as sb
rec = {'inn': '7810509293', 'name': 'ООО "СЗУК"', 'kpp': '781001001',
       'accountId': '40702810800000006326/044030869', 'sum': '7 258,88', 'no': '4208', 'date': '10 декабря 2026'}
body = sb.body(rec, funds.pick(rec)[1])
assert body['Data']['accountCode'] == '40702810820000309401', body['Data']
assert body['Data']['bankCode'] == '044525104', body['Data']
assert body['Data']['paymentAmount'] == 7258.88, body['Data']

# 5. фонд не настроен — платим с основного (пустой счёт), без падения
funds.accounts = lambda: {}
f, a = funds.pick({'name': 'ООО "СЗУК"'})
assert f == 'Услуги для бизнеса' and a == '', (f, a)
assert 'не задан' in funds.line({'name': 'ООО "СЗУК"'})

print('OK test_funds')
