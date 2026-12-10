"""Заявка ООО «ГЕОТЕХНОЛОГИЯ СПБ» (30.11): таблица ПОГРУЗКА | РАЗГРУЗКА развёрнута построчно, груз — заголовки подряд и значения подряд,
рядом — данные водителя (дата выдачи ВУ не должна стать датой рейса). Текст обезличен: tests/zayavki/geotech_pdf.txt.
Запуск: python3 tests/test_zayavka_geotech.py"""
import datetime
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from utils.zayavka_fields import parse

got = parse(open(os.path.join(ROOT, 'tests', 'zayavki', 'geotech_pdf.txt'), encoding='utf-8').read())
WANT = dict(date=datetime.date(2026, 11, 30), load='Санкт-Петербург, СОШ ВО Бульвар Головнина 11', unload='Ольгинская дорога д.2',
            load_contact='Евгений, +7 (900) 000-00-03', unload_contact='Инна, 79000000004',
            customer='Общество с ограниченной ответственностью «ГЕОТЕХНОЛОГИЯ СПБ»', inn='7807039055',
            price=8400, nds='без НДС', car='М277НО198')
bad = 0
for k, v in WANT.items():
    if got[k] != v:
        print(f'❌ {k}: ждали {v!r}, получили {got[k]!r}'); bad += 1
for part in ('Металоконструкции', '3', '15,6'):
    if part not in got['cargo']:
        print(f'❌ cargo: нет {part!r} в {got["cargo"]!r}'); bad += 1
if '—' in got['cargo']:
    print(f'❌ cargo содержит «—»: {got["cargo"]!r}'); bad += 1
print('OK' if not bad else f'ОШИБОК: {bad}')
sys.exit(1 if bad else 0)
