"""1.12: заявка «Ракеты» пришла после начала заказа №17 — находим заказ по дате и адресам / водителю / почте."""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.modules.setdefault('config', types.SimpleNamespace())
from utils import zayavka_glue as g, bank_store  # noqa: E402

T = lambda i, uid, time, track: types.SimpleNamespace(id=i, user_id=uid, time=time, track=track, status='unpay')  # noqa
tracks = [T(16, 7, '01.12.2026', 'Головнина 11 - Ольгинская дорога 2'),
          T(17, 7, '01.12.2026', 'д. Екатериновка, ул. Заболонского (заезд через АЗС)'),
          T(15, 7, '30.11.2026', 'Большевиков 52к9 - Обручевых')]
raketa = {'fields': {'date': '01.12.2026', 'load': 'Л.О. Всеволожский р-н Куйвозовское с.п. дер.Екатериновка, ул.Заболонского',
                     'unload': 'г.Санкт-Петербург, Новгородская ул.'}}
bank_store.load = lambda name: {}
t, why = g.pick(raketa, tracks, {7: 'наволоцкий'}, linked={16})
assert t.id == 17 and 'адреса' in why, (t, why)
# по почте: «Данные перевозчика — водитель Наволоцкий» уходили на mail.raketa@yandex.ru; адреса не совпали
bank_store.load = lambda name: {'m1': {'to': 'mail.raketa@yandex.ru', 'subject': 'Данные перевозчика ООО«АРМАДА» — водитель Наволоцкий Е.Н.'}}
other = {'fields': {'date': '01.12.2026', 'load': 'Шушары', 'unload': 'Парнас'}, 'mail_reply_to': 'mail.raketa@yandex.ru'}
t, why = g.pick(other, [tracks[1]], {7: 'наволоцкий'}, linked=set())
assert t.id == 17 and 'Данные перевозчика' in why, why
# два одинаково подходящих заказа — не гадаем
assert g.pick({'fields': {'date': '01.12.2026'}, 'rider_id': 7}, tracks[:2], {}, linked=set()) == (None, '')
# другая дата и другие адреса — нет
assert g.pick({'fields': {'date': '05.12.2026', 'load': 'Мурино', 'unload': 'Кудрово'}}, tracks, {}, set()) == (None, '')
# 1.12: к заказу привязан набросок без заказчика — for_track отдаёт настоящую заявку, набросок не мешает склейке
import tempfile
from utils import zayavka_queue as zq, zayavka_store as store
store.BASE = tempfile.mkdtemp()
z1 = store.new(); store.save(z1, track_id=17, sent=True, text='🚛 Заказ «Ракета» (пилорама)', fields={'load': 'д. Екатериновка', 'customer': ''})
assert zq.for_track(17)[0] == z1 and not zq.full(store.load(z1))
z2 = store.new(); store.save(z2, track_id=17, fields={'customer': 'ООО «Ракета»', 'inn': '9713019667', 'price': 7500})
assert zq.for_track(17)[0] == z2 and zq.full(store.load(z2))
assert zq.for_track(99) == (None, None)
assert zq.for_track(17, driver=True)[0] == z1  # водителю — то, что ему уходило
print('OK')
