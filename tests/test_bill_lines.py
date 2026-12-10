import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import supplier_bills as s

assert s.lines({'no': '123', 'date': '05.12.2026', 'nds': '2 928,00'}) == \
    '\nСчёт № 123 от 05.12.2026\nНазначение: Оплата по счёту № 123 от 05.12.2026. В т.ч. НДС 2 928,00 руб.'
t = s.lines({'subject': 'Счёт ГСИ', 'who': 'ГСИ'})
assert 'номер не нашёл' in t and 'дату не нашёл' in t and 'Назначение: Оплата: Счёт ГСИ' in t
print('ok')
