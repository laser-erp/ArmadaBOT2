"""7.12: время прибытия («На загрузке») и окончания («Закрыть заказ») — подтверждение и часы для почасовой ставки.
Запуск: python tests/test_trip_times.py"""
import datetime
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from utils import trip_times as tt, hourly  # noqa: E402

D = datetime.datetime
ref = tt.arrive(5, D(2026, 12, 4, 9, 55))
assert ref == 'u5' and tt.get('u5')['arrive'] == '2026-12-04T09:55'
assert tt.shift('u5', 'arrive', -15) == '2026-12-04T09:40'
assert tt.finish(5, 20, D(2026, 12, 4, 17, 40)) == '20'
assert tt.get(20) == {'arrive': '2026-12-04T09:40', 'finish': '2026-12-04T17:40'} and not tt.get('u5')
assert tt.hours(20) == 8.0
h = hourly.parse('1 200р. без НДС (4+2)')
assert hourly.total(h, tt.hours(20)) == 12000
tt.shift('20', 'finish', 30)
assert tt.hours(20) == 8.5 and tt.hm(tt.get(20)['finish']) == '18:10'
assert tt.hours(99) is None
# 7.12: «время прибытия считаем от времени, указанного в заявке» — оно главнее отметки «На загрузке»
from utils import zayavka_queue as zq  # noqa: E402
META = {'fields': {'date': '04.12.2026', 'time': 'к 09:00'}}
zq.for_track = lambda t: ('z1', META)
zq.current = lambda uid, now: ('z1', META)
assert tt.planned(20) == D(2026, 12, 4, 9, 0) and tt.planned(None, 5) == D(2026, 12, 4, 9, 0)
assert tt.arrival(20) == '2026-12-04T09:00'  # приехал в 09:55, а в заявке 09:00 — считаем с 09:00
tt.shift('20', 'finish', -30)  # выше окончание сдвинули на 18:10 — вернули 17:40
assert tt.hours(20) == 8.67, tt.hours(20)  # 09:00–17:40
assert hourly.total(h, tt.hours(20)) == 12804
META['fields'] = {'date': '04.12.2026', 'time': ''}  # в заявке времени нет — по отметке бота
assert tt.planned(20) is None and tt.arrival(20) == '2026-12-04T09:40' and tt.hours(20) == 8.0
# 16.12 (аудит 1.15): в заявке вчерашняя дата (15.12 вместо 16.12) — часы от фактического прибытия, не +24 ч
META['fields'] = {'date': '15.12.2026', 'time': 'к 13:00'}
tt.arrive(9, D(2026, 12, 16, 13, 2))
tt.finish(9, 30, D(2026, 12, 16, 17, 12))
assert tt.planned(30) == D(2026, 12, 15, 13, 0)  # план остался приоритетным по своей дате
assert tt.arrival(30) == '2026-12-16T13:02', tt.arrival(30)  # дата плана ≠ дате финиша → фактическое
assert tt.hours(30) == 4.17, tt.hours(30)  # 13:02–17:12 = 4 ч 10 мин, а не 28 ч
# без фактического прибытия и с чужой датой плана часы не считаем (а не +24 ч)
tt._save({**tt._load(), '31': {'finish': '2026-12-16T17:12'}})
assert tt.arrival(31) == '' and tt.hours(31) is None
print('OK')
