"""11.12: повторное письмо по одному счёту не плодит пустой дубль, уведомление не считается счётом.
Случай из жизни (СЗУК, счёт № 4208): первое письмо — с суммой, второе — без; кнопка «Платёжка» на дубле
просила сумму, хотя полный счёт уже был. Запуск: python tests/test_supplier_bill_dup.py"""
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from utils import supplier_bills as sb  # noqa: E402

BILL = ('Счет на оплату № 4208 от 10 декабря 2026\nПоставщик: ООО "СЗУК" ИНН 7810509293 КПП 781001001\n'
        'Банк получателя АО "КАБ "Викинг" г. Санкт-Петербург БИК 044030869\n'
        'Сч. № 40702810800000006326\nПокупатель: ООО «АРМАДА» ИНН 7802655283\n'
        'Всего к оплате: 7 258,88\nВ том числе НДС: 1 294,30')
letter = {'from': 'nevman@spb-rent.info', 'subject': 'Документы для ООО "АРМАДА" от ООО "СЗУК"'}
info = {'who': 'Аренда офиса (ГСИ)', 'sum': '', 'due': '', '_text': BILL}

# 1. первый счёт — заведён целиком
a = sb.new(letter, info, BILL)
assert a == '1', a
rec = sb.get(a)
assert rec['sum'] == '7 258,88' and rec['no'] == '4208' and rec['inn'] == '7810509293', rec
assert not sb.missing(rec), sb.missing(rec)

# 2. второе письмо той же переписки, без суммы, но с номером — та же запись, сумма цела
b = sb.new(letter, {'who': 'Аренда офиса (ГСИ)'}, 'Счет на оплату № 4208 от 10 декабря 2026')
assert b == a, (b, a)
assert sb.get(a)['sum'] == '7 258,88', sb.get(a)
assert list(bank_store.load('supplier_bills')) == ['1'], bank_store.load('supplier_bills')

# 3. уведомление «новые документы» без суммы и номера — не счёт (раньше становился пустым счётом)
c = sb.new({'from': 'noreply@spb-rent.info', 'subject': 'Личный кабинет арендатора: новые документы'},
           {'who': 'Аренда офиса (ГСИ)'}, 'В личном кабинете новые документы')
assert c is None, c
assert list(bank_store.load('supplier_bills')) == ['1'], bank_store.load('supplier_bills')

# 4. тот же номер, но другая сумма — запись та же, известная сумма не затирается
d = sb.new(letter, info, BILL.replace('7 258,88', '7 300,00'))
assert d == a and sb.get(a)['sum'] == '7 258,88', (d, sb.get(a))

# 5. другой счёт того же поставщика — новая запись
e = sb.new(letter, info, BILL.replace('№ 4208', '№ 4209').replace('7 258,88', '1 100,00'))
assert e != a and sb.get(e)['no'] == '4209' and sb.get(e)['sum'] == '1 100,00', (e, sb.get(e))
print('ok: дубли склеены, уведомление не счёт, сумма не затёрта')
