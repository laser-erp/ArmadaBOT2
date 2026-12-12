"""11.12 (этап C): финансовая модель — прибыль, безубыточность, сценарии, разбор параметров с листа.
Запуск: python tests/test_model.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import model  # noqa: E402

p = model.params()
assert p['fixed'] == {'Аренда помещения': 16239, 'Аренда машины': 5000}, p['fixed']
assert p['salary_pct'] == 30.0, p['salary_pct']

# 1. обычный сценарий: 30 рейсов × 10 000; топливо 30×120×18/100×84 = 54 432; ЗП 90 000; постоянные 21 239
r = model.calc(p)
assert abs(r['revenue'] - 300000) < 1, r
assert abs(r['fuel'] - 54432) < 1, r
assert abs(r['salary'] - 90000) < 1, r   # 30% от 300 000
assert abs(r['fixed'] - 21239) < 1, r
assert abs(r['tax'] - 24000) < 1, r
assert abs(r['profit'] - (300000 - 54432 - r['repair'] - 90000 - 21239 - 24000)) < 1, r
assert abs(r['repair'] - (30 * 120 * 5.5)) < 1, r['repair']   # ремонт 4 + шины 1,5 ₽/км

# 2. безубыточность считается и сходится: при таком числе рейсов прибыль ≈ 0
need = r['breakeven']
p2 = model.params({'trips': need})
assert abs(model.calc(p2)['profit']) < 1, model.calc(p2)['profit']

# 3. сценарии: плохой меньше обычного, хороший больше
sc = dict(model.scenarios(p))
assert sc['плохой']['profit'] < sc['обычный']['profit'] < sc['хороший']['profit'], sc

# 4. параметры с листа (строки с пробелами и запятыми) разбираются
p3 = model.params({'trips': ' 42 ', 'rate': '10 500', 'fuel': '18,5', 'fixed': {'Аренда машины': '5 000'}})
assert p3['trips'] == 42 and p3['rate'] == 10500 and p3['fuel'] == 18.5, p3
assert p3['fixed'] == {'Аренда машины': 5000}, p3['fixed']  # пришли с листа — умолчания не подмешиваются

# 5. отчёт содержит сценарии и безубыточность
t = model.text(p)
assert 'Модель' in t and 'плохой' in t.lower() and 'в ноль' in t.lower(), t

# 6. при убыточном рейсе безубыточности нет и это сказано
p4 = model.params({'rate': 3000, 'salary_pct': 90})
assert model.calc(p4)['breakeven'] is None
assert 'В ноль не выходит' in model.text(p4)

# 7. параметры с листа «Модель» читаются по подписям (блок ПАРАМЕТРЫ / ПОСТОЯННЫЕ)


class WS:
    def get_all_values(self):
        return [
            ['ПАРАМЕТРЫ', '', ''],
            ['Показатель', 'Значение', ''],
            ['Рейсов в месяц', '40', ''],
            ['Км за рейс', '150', ''],
            ['Ставка за рейс, ₽', '10 500', ''],
            ['', '', ''],
            ['ПОСТОЯННЫЕ (₽/мес)', '', ''],
            ['Аренда помещения', '16 239', ''],
            ['Аренда машины', '5 000', ''],
            ['', '', ''],
            ['РЕЗУЛЬТАТЫ', '', ''],
        ]


from gs import model_sheet  # noqa: E402
got = model_sheet.read_params(WS())
assert got['trips'] == 40 and got['km'] == 150 and got['rate'] == 10500, got
assert got['fixed'] == {'Аренда помещения': 16239, 'Аренда машины': 5000}, got['fixed']
p5 = model.params(got)
assert p5['rate'] == 10500

# 8. ЗП владельца и НДФЛ: на руки 87%, в фирме остаток
p6 = model.params({'owner': 120000})
r6 = model.calc(p6)
assert r6['owner'] == 120000 and abs(r6['net_owner'] - 104400) < 1, r6['net_owner']
assert abs(r6['left'] - (r6['profit'] - 120000)) < 1, r6['left']

# 9. сколько рейсов нужно на 120 000: сходится — при этом числе прибыль ≈ 120 000
need = model.for_owner(p6, 120000)
p7 = model.params({**p6, 'trips': need, 'owner': 0})
assert abs(model.calc(p7)['profit'] - 120000) < 1, model.calc(p7)['profit']

# 10. таблица владельца: 120 000 → на руки 104 400
tab = model.owner_table(model.params())
row120 = [x for x in tab if x[0] == 120000][0]
assert abs(row120[1] - 104400) < 1 and row120[2] > 0, row120
assert 'на руки' in model.text(model.params({'owner': 120000}))

# 11. подписи с единицами («Расход, л/100 км») читаются, а не заменяются умолчаниями
class WS2:
    def get_all_values(self):
        return [['ПАРАМЕТРЫ'], ['Показатель', 'Значение'],
                ['Рейсов в месяц', '24'], ['Расход, л/100 км', '14,5'], ['Ставка за рейс, ₽', '7 200']]

from gs import model_sheet  # noqa: E402
got = model_sheet.read_params(WS2())
assert got.get('trips') == 24 and got.get('fuel') == 14.5 and got.get('rate') == 7200, got

print('ok: модель считает прибыль, безубыточность и сценарии')
