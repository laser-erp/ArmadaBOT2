"""Путевой лист из ЕТО (utils/waybill). Запуск: python tests/test_waybill.py"""
import datetime
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STORE = {}
sys.modules['utils.bank_store'] = types.SimpleNamespace(load=lambda k: STORE.get(k), save=STORE.__setitem__)
import utils  # noqa: E402
utils.bank_store = sys.modules['utils.bank_store']
bank_store = sys.modules['utils.bank_store']
from utils import waybill  # noqa: E402
import pymupdf as fitz  # noqa: E402

STORE['driver_docs'] = {'Наволоцкий Е.Н.': {'vu': '78 12 345678 от 01.02.2020', 'snils': '123-456-789 00'}}
no, pdf = waybill.make('М277НО198', 'Наволоцкий Е.Н.', '283100', '3/4', datetime.datetime(2026, 12, 3, 7, 45))
assert no == 1 and waybill.make('М277НО198', 'x', '1', '1')[0] == 2
doc = fitz.open(stream=pdf, filetype='pdf')
txt = ' '.join(doc[0].get_text().split())
assert 'Путевой лист грузового автомобиля № 1' in txt and '283100' in txt and '474864' in txt, txt[:400]
assert 'ОГРН 1187847037608' in txt and 'возвращения с линии' in txt and 'грузовой автомобиль' in txt
assert 'с 03.12.2026 07:45 по 03.12.2026 23:59' in txt and 'Предрейсовый медосмотр' in txt
assert '78 12 345678 от 01.02.2020' in txt and '123-456-789 00' in txt and 'договора перевозки грузов' in txt
assert 'ЕТО пройдено' not in txt and 'выпуска на линию' in txt
import importlib.util  # noqa: E402
sys.modules.setdefault('config', types.SimpleNamespace(admin=[1]))
_sp = importlib.util.spec_from_file_location('dd', os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'handlers', 'admin', 'driver_docs.py'))
_dd = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(_dd)
parse = _dd.parse
assert parse('Наволоцкий Е.Н.; 78 12 345678 от 01.02.2020; 123-456-789 00')[1]['snils'] == '123-456-789 00'
assert parse('кривая строка') is None
doc[0].get_pixmap(dpi=60).save('/tmp/claude-0/wb.png')
os.chdir(__import__('tempfile').mkdtemp())
n, _ = waybill.make('М277НО198', 'Наволоцкий Е.Н.', uid=7, when=datetime.datetime(2026, 12, 3, 7, 30))
waybill.note(7, out_odo='283100', fuel='3/4')
waybill.note(7, out_time='03.12.2026 08:10')
waybill.note(7, out_time='03.12.2026 13:00')  # второй «Выехал» — не перезаписывает
no2, pdf2, text = waybill.close(7, 283240, datetime.datetime(2026, 12, 3, 19, 5))
assert no2 == n and 'выпуск на линию: 03.12.2026 08:10, одометр 283100 км' in text, text
assert 'возвращение с линии: 03.12.2026 19:05, одометр 283240 км' in text
t2 = ' '.join(fitz.open(stream=pdf2, filetype='pdf')[0].get_text().split())
assert '283240' in t2 and '03.12.2026 08:10' in t2 and os.path.exists(f'files/waybills/{n}.pdf')
assert waybill.close(7, 1) is None
print('OK')
# 2.12: контроль по приказу № 9 — строка журнала и отметка в путевом листе
import importlib.util  # noqa: E402,F811
_sp2 = importlib.util.spec_from_file_location('ec', os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'handlers', 'user', 'eto_check.py'))
_ec = importlib.util.module_from_spec(_sp2)
_sp2.loader.exec_module(_ec)
a = {'car_number': 'М277НО198', 'mileage': '283100', 'rider': 'Наволоцкий Е.Н.'}
ln = _ec.journal_line(a, datetime.datetime(2026, 12, 3, 7, 40), True)
assert ln == '03.12.2026 07:40 · 474864 М277НО198 · одометр 283100 км · контролёр Наволоцкий Е.Н. · пройден', ln
assert 'НЕ пройден (стоп-сигнал)' in _ec.journal_line(a, datetime.datetime(2026, 12, 3, 7, 40), False, 'стоп-сигнал')
n3, _ = waybill.make('М277НО198', 'Наволоцкий Е.Н.', uid=8)
waybill.note(8, control='03.12.2026 07:40, выпуск на линию разрешён')
_, pdf3, _ = waybill.close(8, 283200)
assert 'выпуск на линию разрешён' in ' '.join(fitz.open(stream=pdf3, filetype='pdf')[0].get_text().split())
print('OK2')

# 16.12: перезапись фактов ЕТО (водитель прошёл на другой машине / после провала) и повтор «Открыть смену»
n4, _ = waybill.make('М277НО198', 'Наволоцкий Е.Н.', uid=9)
waybill.note(9, car='М277НО198', out_odo='100', fuel='1/4', control='03.12.2026 08:00, выпуск на линию не разрешён')
waybill.note(9, car='О535МВ198', out_odo='120', fuel='1/2',
             control='03.12.2026 09:00, выпуск на линию разрешён', replace=True)
d9 = bank_store.load('waybill_day')['9']
assert d9['car'] == 'О535МВ198' and d9['out_odo'] == '120' and d9['fuel'] == '1/2'
assert 'выпуск на линию разрешён' in d9['control'] and 'не разрешён' not in d9['control'], d9
waybill.note(9, out_time='03.12.2026 09:10')
waybill.note(9, out_time='03.12.2026 10:00')  # повторный «Выехал» время не меняет
assert bank_store.load('waybill_day')['9']['out_time'] == '03.12.2026 09:10'
no_day, pdf_day = waybill.day(9)  # уже открытый лист — тот же номер, без нового
assert no_day == n4 and pdf_day[:4] == b'%PDF' and (bank_store.load('waybill_no') or {})['n'] == n4
assert 'выпуск на линию разрешён' in ' '.join(fitz.open(stream=pdf_day, filetype='pdf')[0].get_text().split())
print('OK3 (replace/day)')
