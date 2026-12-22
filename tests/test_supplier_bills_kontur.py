"""Счёт-оферта Контура (Diadoc API «Логистика», 23 400 ₽, без НДС) — распознаётся как счёт поставщика."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import supplier_bills
TEXT = '''СЧЕТ-ОФЕРТА № 26934909308 от 22.12.2026
Лицензиар
АО «ПФ «СКБ Контур»
ИНН 6663003127 КПП 997750001
Банковские реквизиты для проведения оплаты
Получатель АО «ПФ «СКБ Контур»
Расч. счет 40702810910010025728
Корр. счет 30101810500000000904
БИК 046577904
Банк получателя ПАО "Контур.Банк"
Лицензиат Общество с ограниченной ответственностью "Армада"
ИНН 7802655283 КПП 781001001
Право использования программы для ЭВМ «Контур.Диадок», API-лицензия для сервиса «Логистика» сроком на 12 месяцев
ИТОГО:
Без НДС
23400,00
Всего на сумму: двадцать три тысячи четыреста рублей 00 копеек.
Без НДС.
'''
r = supplier_bills.parse(TEXT)
assert r['no'] == '26934909308', r
assert r['date'] == '22.12.2026', r
assert r['sum'] == '23400,00', r
assert r['nds'] == 'Без НДС', r
assert r['name'] == 'АО «ПФ «СКБ Контур»', r
assert r['inn'] == '6663003127', r
assert r['kpp'] == '997750001', r
print('OK', r)

from utils import supplier_bill_purpose as bp
p = bp.purpose(r)
assert 'FW:' not in p, p
assert 'право использования' in p.lower(), p
assert '«' not in p and '»' not in p, p
assert 'Без НДС' in p and 'В т.ч. НДС Без' not in p, p
b = supplier_bills.body(r, '40702810820000309401/044525104')
assert '«' not in b['Data']['counterpartyName'] and '»' not in b['Data']['counterpartyName'], b
print('PURPOSE', p)
