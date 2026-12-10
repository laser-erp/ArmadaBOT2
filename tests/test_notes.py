"""Заметки для Claude: строка в лист, файлы — ссылки или «на сервере». Запуск: python tests/test_notes.py"""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from gs import notes  # noqa: E402


class WS:
    def __init__(self):
        self.cells = {'A1': notes.HEAD}

    def col_values(self, c):
        return [1] * len(self.cells)

    def update(self, rng, values):
        self.cells[rng] = values[0]


ws = WS()
notes._sheet = lambda: ws
assert notes.add('Кнопка «Принял» не пропадает', ['https://drive/1']) == 2
row = ws.cells['A2']
assert row[1] == 'Кнопка «Принял» не пропадает' and row[2] == 'https://drive/1' and row[3] == 'новая', row
from handlers.admin import notes as h  # noqa: E402


def boom(path):
    raise RuntimeError('нет Диска')


notes.upload = boom
assert h._save(['текст 1', 'текст 2'], ['/x/screen_1.jpg']) == 3
assert ws.cells['A3'][1] == 'текст 1\n\nтекст 2' and ws.cells['A3'][2] == 'на сервере: /x/screen_1.jpg', ws.cells['A3']
print('OK')
