"""10.12 (этап B): бюджет месяца — план/факт по статьям и предупреждения (без сети).
Запуск: python tests/test_plan.py"""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='',
                    FUND_ACCOUNTS={})
sys.modules['config'] = cfg
import gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from utils import ledger, plan

# 1. границы месяцев
assert plan.month_bounds(plan.datetime.date(2026, 12, 10)) == ('2026-12-01', '2026-12-31')
assert plan.prev_month_bounds(plan.datetime.date(2026, 12, 10)) == ('2026-11-01', '2026-11-30')

# 2. план↔факт
rows = plan.compare({'Топливо': 23000, 'Аренда помещения': 16000}, {'Топливо': 25000, 'Почта': 500})
by = {r['cat']: r for r in rows}
assert by['Топливо']['left'] == -2000 and round(by['Топливо']['pct']) == 109, by['Топливо']
assert by['Аренда помещения']['left'] == 16000 and by['Аренда помещения']['fact'] == 0
assert by['Почта']['plan'] == 0 and by['Почта']['pct'] is None, by['Почта']

# 3. предупреждение о перерасходе (план превышен заметно)
warn = plan.alerts(rows)
assert any('Топливо' in w and 'перерасход' in w for w in warn), warn

# 4. налоги: в фонде не хватает к 5-му
ledger.balances = lambda: [('Налоги', 5000.0), ('Основной', 1000.0)]
plan.income = lambda start=None, end=None: 100000.0
warn = plan.alerts([], plan={'Налоги': 8000})
assert any('Налоги' in w and 'не хватает' in w for w in warn), warn
ledger.balances = lambda: [('Налоги', 20000.0)]
assert not any('Налоги' in w for w in plan.alerts([], plan={'Налоги': 8000}))

# 5. текст для бота
plan.actual = lambda start=None, end=None: {'Топливо': 25000.0, 'Аренда помещения': 8000.0}
plan.history_plan = lambda: {'Топливо': 23000, 'Аренда помещения': 16000}
plan.income = lambda start=None, end=None: 100000.0
ledger.balances = lambda: [('Налоги', 12000.0), ('Услуги для бизнеса', 8000.0)]
txt = plan.text('2026-12-01', '2026-12-31')
assert 'Бюджет' in txt and 'Топливо: план 23 000 / факт 25 000' in txt, txt
assert 'Поступления: 100 000' in txt, txt

print('OK test_plan')
