"""Чеки Почты России (распознанные фото 25.11) → трек, получатель, дата, почта. Запуск: python tests/test_post_receipt.py"""
import datetime
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from utils.post_receipt import parse, same_customer, norm  # noqa: E402


def text(name):
    return open(os.path.join(ROOT, 'tests', 'cheki', name + '.txt'), encoding='utf-8').read()


r = parse(text('lunev'))
assert r['track'] == '19435556025869' and r['cost'] == 148.6 and same_customer(r['to'], 'ИП Лунев Алексей Владимирович'), r
assert not same_customer(r['to'], 'ООО «АТП-15 Логистика»')
r = parse(text('alt_linii'))
assert r['track'] == '80515927808845' and r['date'] == datetime.date(2026, 11, 23), r
assert r['to'] == 'ООО Альтернативные линии Северо-Запад' and same_customer(r['to'], 'ООО «Альтернативные линии Северо-Запад»')
r = parse(text('mironchuk_2411'))  # трек не прочитался — бот спросит
assert r['track'] == '' and r['date'] == datetime.date(2026, 11, 25) and r['cost'] == 131.4, r
assert same_customer(r['to'], 'ИП Мирончук')
r = parse(text('mironchuk_0611_myatyj'))
assert r['cost'] == 163.0 and same_customer(r['to'], 'ИП Мирончук'), r
txt = ('Кассовый чек\nПисьмо заказное\nОтправитель: ООО АРМАДА\nООО АТП - 15 ЛОГИСТИКА\n1 РПО № 19435556025852 0.00*1\n'
       'Адресат: ООО АТП - 15 ЛОГИСТИКА\nИТОГ =143.60\nАО "ПОЧТА РОССИИ"\n25.11.26 19:55')
assert parse(txt) == {'track': '19435556025852', 'to': 'ООО АТП-15 ЛОГИСТИКА', 'date': datetime.date(2026, 11, 25),
                      'cost': 143.6}, parse(txt)
assert same_customer('ООО АТП-15 ЛОГИСТИКА', 'ООО «АТП-15 Логистика»')
assert parse('ДОГОВОР-ЗАЯВКА №5\nЗагрузка: Салова 27\nСтавка 9000') is None
assert parse('Кассовый чек\nБампер Валдай 10906.00\nООО БалтКам') is None  # не почта — не чек отправки
# 16.12 (аудит 3.3): полные формы организаций — как ООО/ИП
assert norm('Общество с ограниченной ответственностью «АТП-15 Логистика»') == norm('ООО «АТП-15 Логистика»') == 'атп-15 логистика'
assert norm('Индивидуальный предприниматель Лунев Алексей') == norm('ИП Лунев Алексей')
assert same_customer('Индивидуальный предприниматель Лунев Алексей Владимирович', 'ИП Лунев Алексей Владимирович')
assert same_customer('Общество с ограниченной ответственностью «АТП-15 Логистика»', 'ООО «АТП-15 Логистика»')
print('OK')
