"""Группы «−/+»: заказы дня — группа (развёрнута), прошлые дни свёрнуты, прошлый месяц — группа (свёрнута).
Запуск: python3 tests/test_row_groups.py"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gs import row_groups as rg


def r(c=''):
    row = [''] * 26
    row[2] = c
    return row


rows = [r() for _ in range(rg.FIRST_ROW)]
rows += [r('НОЯБРЬ 2026'), r('29.11.2026'), r('29.11.2026'), r('30.11.2026'), r('30.11.2026'), r('2'), r('ДЕКАБРЬ 2026'),
         r('01.12.2026'), r('01.12.2026')]
N = rg.FIRST_ROW  # 780 — последняя «история»; ноябрь: 782–785 (+ итог дня 785), декабрь: 788–789


class WS:
    id = 7

    def __init__(self, existing):
        self.g, self.batches = existing, []
        self.spreadsheet = types.SimpleNamespace(batch_update=self.batch, fetch_sheet_metadata=self.meta)

    def meta(self, params=None):
        return {'sheets': [{'properties': {'sheetId': 7}, 'rowGroups': self.g}]}

    def batch(self, body):
        self.batches.append(body)
        for q in body['requests']:
            if 'addDimensionGroup' in q:
                self.g.append({'depth': 1, 'range': q['addDimensionGroup']['range']})
            if 'updateDimensionGroup' in q:
                d = q['updateDimensionGroup']['dimensionGroup']
                for g in self.g:
                    if g['range'] == d['range']:
                        g['collapsed'] = d['collapsed']


day29 = {'depth': 1, 'range': {'sheetId': 7, 'dimension': 'ROWS', 'startIndex': N + 1, 'endIndex': N + 3}}
ws = WS([day29])
added, collapsed = rg.apply(ws, rows, N + 8, N + 9, (2026, 12))
ranges = [(g['range']['startIndex'], g['range']['endIndex'], g.get('collapsed', False)) for g in ws.g]
assert (N + 1, N + 5, True) in ranges, ranges       # ноябрь 781..785 (строки 782–785) — группа, свёрнута
assert (N + 7, N + 9, False) in ranges, ranges      # сегодняшний день 788–789 — группа, развёрнута
assert (N + 1, N + 3, True) in ranges, ranges       # прошлый день — свёрнут
assert added == 2 and collapsed == 2
assert rg.apply(ws, rows, N + 8, N + 9, (2026, 12)) == (0, 0)   # второй раз ничего не делает
print('OK')
