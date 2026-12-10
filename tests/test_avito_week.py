"""📊 Авито за неделю: недели API, пополнения из банка, новые заказчики, текст."""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import avito_week as aw  # noqa: E402

D = datetime.date
mon, sun = aw.last_week(D(2026, 12, 7))
assert (mon, sun) == (D(2026, 11, 30), D(2026, 12, 6)), (mon, sun)
assert aw.last_week(D(2026, 12, 13))[0] == D(2026, 11, 30)

H = ['Дата', 'Получатель', 'ИНН', 'Сумма, ₽', 'Назначение', 'Статья', 'Машина', 'Код операции']
bank = [H, ['01.12.2026', 'Банк Точка', '', '1 350,00', 'Покупка товара(Терминал:TBank-Avito …)', 'Реклама', '', '1'],
        ['02.12.2026', 'Яндекс', '', '900', 'Яндекс.Директ', 'Реклама', '', '2'],
        ['06.12.2026', 'Авито', '', '-500', 'Возврат Авито', 'Реклама', '', '3'],
        ['28.11.2026', 'Банк Точка', '', '1350', 'Терминал:TBank-Avito', 'Реклама', '', '4']]
assert aw.topups(bank, mon) == 850 and aw.topups(bank, mon - datetime.timedelta(days=7)) == 1350

cust = [['Заказчик', 'Откуда пришёл', 'Первый заказ'], ['Картон Евро Авто', 'Авито', '19.11.2026'],
        ['Алексей', 'Авито', '19.11.2026'], ['Ратибор', 'Биржа / ТК', '27.11.2026'], ['Без даты', 'Авито']]
assert aw.new_customers(cust, D(2026, 11, 16)) == ['Картон Евро Авто', 'Алексей']
assert len(aw.new_customers(cust, D(2026, 11, 9), 28)) == 2

# реальные недели API 9.12 (расходы уже в ₽)
W = {D(2026, 11, 9): dict(impressions=66, views=5, contacts=3, favorites=0, spend=6432, promo=3608, presence=2824),
     D(2026, 11, 16): dict(impressions=125, views=22, contacts=5, favorites=0, spend=5195, promo=5195, presence=0),
     D(2026, 11, 23): dict(impressions=99, views=11, contacts=7, favorites=0, spend=2454, promo=2454, presence=0),
     D(2026, 11, 30): dict(impressions=13, views=2, contacts=1, favorites=0, spend=708, promo=708, presence=0)}
m4 = aw.total(W, list(W))
assert m4['spend'] == 14789 and m4['contacts'] == 16 and m4['views'] == 40, m4

cur = dict(aw.total(W, [mon]), new=[], topup=0, items=3, wallet=0.8)
t = aw.text(mon, cur, aw.total(W, [D(2026, 11, 23)]), dict(m4, new=2))
assert '30.11–06.12' in t and 'Списано на объявления: 708 ₽ (↓ было 2454)' in t, t
assert 'Показы: 13 (↓ было 99)' in t and 'Контакты: 1 (↓ было 7)' in t, t
assert 'За 4 недели на объявления: 14 789 ₽, контакт ≈ 924 ₽, новый заказчик ≈ 7 394 ₽' in t, t
assert 'В кошельке Авито 0,80 ₽' in t and 'Мало данных' in t, t

t2 = aw.text(mon, dict(spend=None, error='Нет ключей API Авито', new=['ООО Альфа'], topup=1350), {})
assert 'нет данных — Нет ключей' in t2 and 'ООО Альфа' in t2 and 'Пополнено с р/с: 1 350 ₽' in t2, t2
print('ok')
