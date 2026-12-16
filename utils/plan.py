"""Бюджет месяца: план по статьям и план↔факт (этап B, 10.12).
Евгений: «хочу финансовую модель, но это следующий этап» — сначала бюджет: план на месяц по статьям из истории,
факт из всех счетов Точки (utils/ledger), предупреждения о перерасходе и о налогах к 5-му.

План хранится в листе «План» (админ может править); пусто — бот берёт факт прошлого месяца.
"""
import datetime
from collections import defaultdict

from utils import ledger, spend_rules

SKIP = (ledger.TOPUP, ledger.TRANSFER_IN, ledger.TRANSFER_SELF, ledger.RETURN, ledger.INCOME,
        ledger.SELF_IN, ledger.CASH_IN)  # 16.12: свои переводы/внесение наличных — не доход и не расход
DEFAULT_TAX = 0.08   # АУСН: Точка сама кладёт 8% поступлений в фонд «Налоги»
# 10.12: постоянные обязательства (договоры; в прошлом месяце могли не платить — в план всё равно ставим)
FIXED = {'Аренда помещения': 16239, 'Аренда машины': 5000}


def money(v, dec=0):
    return f'{float(v or 0):,.{dec}f}'.replace(',', ' ').replace('.', ',')


def month_bounds(day=None):
    d = day or datetime.date.today()
    start = d.replace(day=1)
    nxt = (start + datetime.timedelta(days=32)).replace(day=1)
    return start.isoformat(), (nxt - datetime.timedelta(days=1)).isoformat()


def prev_month_bounds(day=None):
    d = day or datetime.date.today()
    last_prev = d.replace(day=1) - datetime.timedelta(days=1)
    return month_bounds(last_prev)


def actual(start=None, end=None):
    """{статья: сумма} за период — только расходы (траты из фондов и списания с основного)."""
    start, end = (start, end) if start and end else month_bounds()
    out = defaultdict(float)
    for r in ledger.flows(start, end):
        if r['kind'] in SKIP:
            continue
        cat, _ = spend_rules.guess({'name': r['party'], 'purpose': r['purpose'], 'inn': r.get('inn', '')})
        if cat in spend_rules.NOT_SPEND:  # 10.12: наличные/подотчёт/переводы — не расход, в план не берём
            continue
        out[cat or 'Другое'] += r['amount']
    return dict(out)


def income(start=None, end=None):
    """Сколько пришло на основной счёт за период."""
    start, end = (start, end) if start and end else month_bounds()
    return sum(r['amount'] for r in ledger.flows(start, end) if r['kind'] == ledger.INCOME)


def history_plan():
    """План по умолчанию — факт прошлого месяца (округляем до 100 ₽) + постоянные из договоров."""
    s, e = prev_month_bounds()
    out = {k: round(v, -2) for k, v in actual(s, e).items() if v >= 100}
    for k, v in FIXED.items():
        if v and not out.get(k):
            out[k] = v
    return out


def compare(plan, fact):
    """Строки план↔факт: план, факт, остаток плана, % исполнения."""
    rows = []
    for cat in sorted(set(plan) | set(fact)):
        p, f = float(plan.get(cat, 0)), float(fact.get(cat, 0))
        rows.append({'cat': cat, 'plan': p, 'fact': f, 'left': p - f,
                     'pct': (f / p * 100) if p else None})
    return rows


def alerts(rows=None, plan=None, fact=None):
    """Что требует внимания: перерасход по статье и налоги к 5-му."""
    rows = rows if rows is not None else compare(plan or {}, fact or {})
    out = []
    for r in rows:
        if r['plan'] and r['fact'] > r['plan'] * 1.05 and r['fact'] - r['plan'] >= 500:
            out.append(f'{r["cat"]}: перерасход {money(r["fact"] - r["plan"])} ₽ '
                       f'(план {money(r["plan"])}, факт {money(r["fact"])})')
    try:
        bal = dict(ledger.balances())
    except Exception:
        bal = {}
    taxes = (bal.get('Налоги') or 0) or 0
    got = income()
    need = (plan or {}).get('Налоги') or (got * DEFAULT_TAX)
    if taxes < need:
        out.append(f'Налоги: в фонде {money(taxes)} ₽, к 5-му нужно ≈ {money(need)} — не хватает {money(need - taxes)} ₽')
    return out


def text(start=None, end=None):
    """Свод для бота: план/факт по статьям и предупреждения."""
    start, end = (start, end) if start and end else month_bounds()
    plan = history_plan()
    fact = actual(start, end)
    rows = compare(plan, fact)
    lines = [f'📊 <b>Бюджет {start[8:10]}.{start[5:7]}–{end[8:10]}.{end[5:7]}</b>',
             f'Поступления: {money(income(start, end))} ₽', '']
    for r in sorted(rows, key=lambda x: -max(x['plan'], x['fact'])):
        pct = '—' if r['pct'] is None else f'{r["pct"]:.0f}%'
        lines.append(f'{r["cat"]}: план {money(r["plan"])} / факт {money(r["fact"])} ({pct})')
    warn = alerts(rows)
    if warn:
        lines += ['', '⚠️ ' + '\n⚠️ '.join(warn)]
    return '\n'.join(lines)
