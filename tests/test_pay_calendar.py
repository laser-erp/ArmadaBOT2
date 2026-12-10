"""Платёжный календарь: строка по счёту, даты отправки/получения, трек, оплата. Запуск: python tests/test_pay_calendar.py"""
import datetime
import os
import re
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
import gs.gs  # noqa: E402
from gs import pay_calendar as pc  # noqa: E402


class WS:
    def __init__(self):
        head = [['Платёжный календарь'], ['…'], [], ['Итоги'], ['', '', '7 000 ₽'], [],
                ['№ заказа за день', 'Дата рейса', 'Заказчик', 'Сумма, ₽']]
        self.rows = head + [['1', '11.11.2026', 'ООО «НИКСТАР»', '8 000 ₽']] + [['', '', '', '', '', '', '', '', '', '']] * 5
        self.cells = {}

    def insert_row(self, values, index, value_input_option=None):
        self.rows.insert(index - 1, list(values))

    def unmerge_cells(self, rng):
        self.unmerged = getattr(self, 'unmerged', []) + [rng]

    def get_all_values(self):
        return [list(r) for r in self.rows]

    def update(self, rng, values, value_input_option=None):
        assert value_input_option == 'USER_ENTERED'
        col, row = re.match(r'([A-Z]+)(\d+)', rng).groups()
        for j, v in enumerate(values[0]):
            c = chr(ord(col) + j)
            self.cells[f'{c}{row}'] = v
            r = int(row) - 1
            while len(self.rows) <= r:
                self.rows.append([])
            self.rows[r] = (list(self.rows[r]) + [''] * 14)[:14]
            self.rows[r][ord(c) - 65] = v


ws = WS()
book = types.SimpleNamespace(worksheet=lambda n: ws if n == 'Платёжный календарь' else None,
                             sheet1=types.SimpleNamespace(acell=lambda a: types.SimpleNamespace(value='2')))
gs.gs._book = lambda: book
pc._book = lambda: book
gs.gs.find_id = lambda i: 812

assert pc.free_row(ws.get_all_values()) == 9
rec = {'bill': 'B1', 'bill_no': '77', 'name': 'ИП Лунев Алексей Владимирович', 'amount': 8000, 'term': '7',
       'load_date': '25.11.2026', 'track_id': '13'}
assert pc.add(rec) == 9
c = ws.cells
assert [c['A9'], c['B9'], c['C9'], c['D9']] == ['2', '25.11.2026', 'ИП Лунев Алексей Владимирович', 8000.0], c
assert c['E9'] == 'Счёт №77; 7 раб. дней с получения документов' and c['K9'] == 7 and c['L9'] == 812, c
assert c['H9'].startswith('=IF(OR(G9') and c['J9'].startswith('=IF(AND(C9')  # 1.12: формулы — всегда (ниже заготовки их нет)
rec['cal_row'] = 9
assert pc.add(rec) == 9  # повтор — та же строка
gs.gs.find_id = lambda i: 813  # другой рейс — другая строка основной таблицы
assert pc.add({**rec, 'cal_row': None, 'name': 'ООО Ромашка', 'term': '30c', 'bill_no': '78'}) == 10
assert c['H10'] == '=IF(G10="";"";G10+30)' and c['K10'] == ''
pc.put(9, 'sent', '2026-11-26')
pc.put(9, 'track', '19435556022127')
pc.put(9, 'post', 143.6)
assert c['F9'] == '26.11.2026' and c['M9'] == "'19435556022127" and c['N9'] == 143.6

# бот: даты и список «не отправлены»
from utils import bank_store, pay_cal  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
bank_store.save_doc('z1', bill='B1', bill_no='77', name='ИП Лунев', amount=8000, term='0', cal_row=9)
bank_store.save_doc('z2', bill='B2', bill_no='78', name='ООО Ромашка', amount=9000, term='5')
from handlers.admin.bank_post import parse_date, not_sent, waiting  # noqa: E402
assert parse_date('25.11', datetime.date(2026, 11, 26)) == datetime.date(2026, 11, 25)
assert parse_date('1/12/26') == datetime.date(2026, 12, 1) and parse_date('завтра') is None
assert [d['bill_no'] for d in not_sent()] == ['78', '77']
pay_cal.push('z1', 'sent', '2026-11-26', wait=True)
pay_cal.mark('z1', 'sent', '2026-11-26')
assert bank_store.load('docs')['z1']['docs_sent'] == '2026-11-26' and [d['bill_no'] for d in not_sent()] == ['78']
pay_cal.push('z2', wait=True)  # нет cal_row — строка создаётся
assert bank_store.load('docs')['z2']['cal_row'] == 11, bank_store.load('docs')['z2']
bank_store.save_doc('z1', docs_got='2026-11-28')
assert [k for k, d in waiting()] == ['z2']
from handlers.admin.bank_jobs import summary_text  # noqa: E402
assert '📮 Документы не отправлены: №78 ООО Ромашка' in summary_text(), summary_text()
print('OK')

# 26.11: оплаты из выписки → календарь (только однозначные пары)
from utils import pay_match  # noqa: E402
rows = [(14, 'ООО «Альтернативные линии Северо-Запад»', '8 130 ₽'), (19, 'ООО «Логистический Путь»', '6 000 ₽'),
        (20, 'ООО «АТП-15 Логистика»', '6 000 ₽'), (21, 'ИП Мирончук', '9 000 ₽'), (11, 'ИП Мирончук', '15 000 ₽')]
txs = [{'id': 'a', 'date': '2026-11-24', 'amount': 8130.0, 'inn': '1', 'name': 'ООО "АЛЬТЕРНАТИВНЫЕ ЛИНИИ СЕВЕРО-ЗАПАД"'},
       {'id': 'b', 'date': '2026-11-25', 'amount': 6000.0, 'inn': '2', 'name': 'ООО "ЛОГИСТИЧЕСКИЙ ПУТЬ"'},
       {'id': 'c', 'date': '2026-11-25', 'amount': 15000.0, 'inn': '3', 'name': 'Мирончук Кирилл Олегович (ИП)'},
       {'id': 'd', 'date': '2026-11-25', 'amount': 6000.0, 'inn': '4', 'name': 'ООО Ромашка'}]
got = {(r, t['id']) for r, n, t in pay_match.match(rows, txs)}
assert got == {(14, 'a'), (19, 'b'), (11, 'c')}, got
ws.rows.append(['', '', 'ООО «Альт»', '8 130 ₽', '', '', '', '', '', ''])
assert (len(ws.rows), 'ООО «Альт»', '8 130 ₽') in pc.unpaid_rows()
print('OK')

# 1.12: условие и дни на оплату — из заявки; строка рейса находится по столбцу L
from utils import act_text  # noqa: E402
geo = 'Условия и форма оплаты:\nБезналичный расчет, 5 б/д по оригиналам счет, акт, ттн/тн, договор-заявка'
h = act_text.term_hint(geo)
assert h.startswith('Условия и форма оплаты') and act_text.term_days(h) == 5, h
assert act_text.term_days('оплата 5–7 р/д по оригиналам') == 7
assert act_text.term_days('без срока') is None
a_g, _, k_m = pc.row_values({'name': 'ООО Х', 'amount': 1, 'cond': h, 'days': 5, 'bill_no': 81})
assert a_g[4].startswith('Счёт №81; Условия и форма оплаты') and k_m[0] == 5, (a_g, k_m)
a_g, _, _ = pc.row_values({'name': 'ООО Х', 'amount': 1, 'cond': 'Условие оплаты — уточнить'})
assert a_g[4] == 'Условие оплаты — уточнить'
rows = [[''] * 12 for _ in range(7)] + [['', '', 'А', '1', '', '', '', '', '', '', '', '809'],
                                         ['', '', 'Б', '1', '', '', '', '', '', '', '', '811']]
assert pc.row_of_trip(rows, 811) == 9 and pc.row_of_trip(rows, 900) is None
# 1.12: реальные хвосты из заявок — без паспорта/ФИО водителя и «Ответственности»
geo2 = ('Условия и форма оплаты: Безналичный расчет, 5 б/д по оригиналам счет, акт, ттн/тн, договор-заявка ФИО водителя '
        'и телефон: Наволоцкий Е.Н., 70000000000 Паспортные данные: 0000')
assert act_text.term_hint(geo2) == 'Условия и форма оплаты: Безналичный расчет, 5 б/д по оригиналам счет, акт, ттн/тн, договор-заявка'
rak = ('Сроки и условия оплаты: 1-2 дня на карту по факту предоставления фото ТТН и корешку об отправке оригиналов по '
       'почте РФ (трек номер обязателен) .Ответственность: * Ответственность сторон')
h = act_text.term_hint(rak)
assert h.endswith('(трек номер обязателен)') and act_text.term_days(h) == 2, h
# обновление строки не стирает вписанное раньше (отправка документов, трек)
r = len(ws.rows) + 1
ws.rows.append(['2', '01.12.2026', 'ООО «Ракета»', '7500', 'x', '01.12.2026', '', '', '', '', '', '816', "'123"])
gs.gs.find_id = lambda i: 816
assert pc.add({'track_id': '17', 'name': 'ООО «Ракета»', 'amount': 7500, 'cond': h, 'days': 2}) == r
assert ws.rows[r - 1][5] == '01.12.2026' and ws.rows[r - 1][12] == "'123" and ws.rows[r - 1][4] == h, ws.rows[r - 1]
# 1.12: свободная строка — подсказка «Новая строка: …» (объединена) → новая строка над ней, подсказка ниже
for k in range(pc.FIRST - 1, len(ws.rows)):  # пустых строк выше нет — свободная только подсказка
    ws.rows[k] = (list(ws.rows[k]) + [''] * 14)[:14]
    ws.rows[k][2] = ws.rows[k][2] or 'занято'
hint = len(ws.rows) + 1
ws.rows.append(['Новая строка: заполните заказчика…'])
gs.gs.find_id = lambda i: 820
r = pc.add({'track_id': '18', 'name': 'ООО «Тест»', 'amount': 1000, 'cond': 'x', 'days': 1})
assert r == hint and ws.rows[r - 1][2] == 'ООО «Тест»' and ws.rows[r][0].startswith('Новая строка'), ws.rows[r - 1:r + 1]
assert f'A{r}:O{r}' in ws.unmerged
# 1.12: у Мирончука срок без слов «срок/условия оплаты»
mir = ('18. Стоимость перевозки 1(одного) а\\м 10 000р. без НДС по оригиналу счета, акта, оригиналу договор заявки, 2 ТТН, '
       'ТН, распечатанные ЭТРН на бумажном носителе 5-7 р/д Марка Гос. Номер а/м')
h = act_text.term_hint(mir)
assert h.startswith('10 000р. без НДС по оригиналу') and h.endswith('5-7 р/д') and act_text.term_days(h) == 7, h
print('OK календарь из заявки')
