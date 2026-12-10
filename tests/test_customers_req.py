"""Лист «Заказчики»: реквизиты контрагентов в столбцах E–N (gs/customers.put_client / get_client).
Запуск: python tests/test_customers_req.py"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class WS:
    def __init__(self):
        self.rows = [['Заказчик', 'Откуда пришёл', 'Первый заказ', 'Кто записал'],
                     ['ООО АТП-15 ЛОГИСТИКА', 'Биржа / ТК', '24.11.2026', 'Евгений']]

    def get_all_values(self): return [list(r) for r in self.rows]
    def col_values(self, c): return [r[0] if r else '' for r in self.rows]
    def acell(self, a1): return types.SimpleNamespace(value=(self.rows[0] + [''] * 20)[ord(a1[0]) - 65])

    def update(self, a1, vals):
        col, row = ord(a1[0]) - 65, int(a1[1:])
        while len(self.rows) < row: self.rows.append([])
        r = self.rows[row - 1]
        r += [''] * (col + len(vals[0]) - len(r))
        r[col:col + len(vals[0])] = vals[0]


ws = WS()
gsmod = types.ModuleType('gs.gs'); gsmod._book = lambda: types.SimpleNamespace(worksheet=lambda n: ws)
sys.modules['gs.gs'] = gsmod
from gs import customers as C  # noqa: E402

atp = {'name': 'ООО «АТП-15 Логистика»', 'term': '7', 'email': 'buh@atp15.ru',
       'req': {'kpp': '780501001', 'accountId': '40702810032340005888/044030786', 'bankCorrAccount': '30101810600000000786',
               'bankName': 'АО "АЛЬФА-БАНК"', 'legalAddress': '198096, СПб, дор. на Турухтанные острова, 5'}}
assert C.put_client('7805412063', atp) == 2  # нашёл существующую строку по названию — дописал справа
assert ws.rows[0][4:6] == ['ИНН', 'КПП'] and ws.rows[1][:4] == ['ООО АТП-15 ЛОГИСТИКА', 'Биржа / ТК', '24.11.2026', 'Евгений']
assert ws.rows[1][4:8] == ['7805412063', '780501001', '40702810032340005888', '044030786'] and len(ws.rows[1]) <= 13  # N не пишем
got = C.get_client('7805412063')
assert got['req'] == atp['req'] and 'term' not in got and got['email'] == 'buh@atp15.ru', got
ws.rows[1][12] = 'new@atp15.ru'  # админ поправил почту в таблице
assert C.get_client('7805412063')['email'] == 'new@atp15.ru'
assert C.put_client('761002429796', {'name': 'ИП Лунев Алексей Владимирович', 'req': {'accountId': '40802810120000529690/044525104'}}) == 3
assert ws.rows[2][0] == 'ИП Лунев Алексей Владимирович' and ws.rows[2][6] == '40802810120000529690'
assert C.get_client('0000000000') == {}
# 30.11: заказчик — по ИНН (столбец E), а не по названию: «ИП Лунев» с тем же ИНН — та же строка
assert C._find(ws.rows, 'ИП Лунев', '761002429796') == 3
assert C._find(ws.rows, 'Другое название', '7805412063') == C._find(ws.rows, '', '7805412063')
# 1.12: строка без названия (только ИНН) не затирается следующим заказчиком; название — из заявок
C._name_of = lambda inn: 'ООО «Альтернативные линии Северо-Запад»' if inn == '7805789366' else ''
n = C.put_client('7805789366', {'post_address': '198260, СПб, ул. Бурцева, 23'})
assert ws.rows[n - 1][0] == 'ООО «Альтернативные линии Северо-Запад»', ws.rows[n - 1]
ws.rows.append(['', '', '', 'бот (реквизиты)', '7700000001'])  # старая строка без названия
m = C.put_client('7700000002', {'name': 'ООО «Новый»'})
assert m == len(ws.rows) and ws.rows[m - 2][4] == '7700000001' and ws.rows[m - 1][0] == 'ООО «Новый»', ws.rows[-2:]
# 1.12: фото карточки без КПП/р/с не стирает их в таблице («Ратибор»)
C.put_client('7805412063', {'name': 'ООО «АТП-15 Логистика»', 'req': {'bankCorrAccount': '30101810600000000786'}})
assert ws.rows[1][5] == '780501001' and ws.rows[1][6] == '40702810032340005888', ws.rows[1]
print('OK')
# 2.12: полные названия в листе = короткие в заявках и основной таблице
assert C.same('Общество с ограниченной ответственностью «Ракета»', 'ООО «Ракета»')
assert C.same('Общество с ограниченной ответственностью «АТП-15 Логистика»', 'ООО АТП-15 ЛОГИСТИКА')
assert C.same('Индивидуальный предприниматель Мирончук Константин Олегович', 'ИП Мирончук')
assert not C.same('Общество с ограниченной ответственностью «Ракета»', 'ООО «Ратибор»')
print('OK full names')
