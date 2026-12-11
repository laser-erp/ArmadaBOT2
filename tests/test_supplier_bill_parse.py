"""10.12: счёт поставщика 1С — бот должен брать данные ИЗ СЧЁТА: сумму («Всего к оплате»),
поставщика (блок «Поставщик/Получатель»), банк (строка над «БИК»), номер и дату.
Раньше сумма не извлекалась вовесе (платёжка просила данные), поставщик подменялся банком,
банк — подписью колонки «Банк получателя». Текст ниже — настоящий счёт №4208 (СЗУК, 10.12).
Запуск: python tests/test_supplier_bill_parse.py"""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='')
sys.modules['config'] = cfg
import gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from utils import supplier_bills as sb

BILL = '''АО "КАБ "Викинг" г. Санкт-Петербург
БИК
044030869
Сч. №30101810200000000869
Банк получателя
ИНН
7810509293
КПП
781001001
Сч. №40702810800000006326
ООО "СЗУК"
Получатель
Счет на оплату № 4208 от 10 декабря 2026 г.
Поставщик
(Исполнитель):
ООО "СЗУК", ИНН 7810509293, КПП 781001001, 196006, Санкт-Петербург г, ул
Цветочная, д. 6, литера АХ, помещ. 1Н (Ч.П.89,90-97), тел.: (812) 447-11-10
Покупатель
(Заказчик):
ООО "АРМАДА", ИНН 7802655283, КПП 781001001, 196006, Город Санкт-Петербург
Товары (работы, услуги)
Кол-во
Ед.
Цена
Сумма
1
Начислено Теплоснабжение по установленному тарифу по договору за Ноябрь 2026 г.
0,937 Гкал
4 261,61
3 993,13
4
Авансовый платеж Теплоснабжение по установленному тарифу по договору за Декабрь 2026 г.
Гкал
3 993,13
3 993,13
Итого:
7 258,88
В том числе НДС:
1 294,30
Всего к оплате:
7 258,88
Всего наименований 5, на сумму 7 258,88 руб.
Семь тысяч двести пятьдесят восемь рублей 88 копеек
'''

p = sb.parse(BILL)
assert p.get('sum') == '7 258,88', p
assert p.get('nds') == '1 294,30', p
assert 'СЗУК' in p.get('name', ''), p
assert p.get('bankName') and 'Викинг' in p['bankName'], p
assert p.get('inn') == '7810509293', p
assert p.get('no') == '4208', p
assert p.get('date') and '10 декабря 2026' in p['date'], p
assert p.get('accountId') == '40702810800000006326/044030869', p
assert p.get('bankCorrAccount') == '30101810200000000869', p
assert sb.missing({'inn': p['inn'], 'name': p['name'], 'accountId': p['accountId'], 'sum': p['sum']}) == [], 'не хватает'

# за что счёт — из таблицы услуг самого счёта (11.12: Евгений «бот должен понимать, за что счёт»)
assert p.get('what') and 'Теплоснабжение' in p['what'], p

# назначение платежа — номер, дата счёта (10.12.2026 для банка) и предмет из счёта
pur = sb.purpose({**p, 'no': p['no'], 'date': p['date']})
assert '4208' in pur and '10.12.2026' in pur, pur
assert 'за теплоснабжение' in pur.lower(), pur

# сумма — числом для банка (пробелы тысяч не мешают)
assert sb.num(p['sum']) == 7258.88, sb.num(p['sum'])

print('OK test_supplier_bill_parse')
