"""1.12: заказчик в таблицу — форма собственности сокращённо, кавычки закрыты. Запуск: python tests/test_org_short.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.org_short import short  # noqa: E402
from utils import zayavka_queue as zq  # noqa: E402

assert short('Общество с ограниченной ответственностью «ГЕОТЕХНОЛОГИЯ СПБ»') == 'ООО «ГЕОТЕХНОЛОГИЯ СПБ»'
assert short('ОБЩЕСТВО С ОГРАНИЧЕННОЙ ОТВЕТСТВЕННОСТЬЮ "Вектор"') == 'ООО "Вектор"'
assert short('Индивидуальный предприниматель Мирончук Константин Олегович') == 'ИП Мирончук Константин Олегович'
assert short('Публичное акционерное общество «Сбербанк»') == 'ПАО «Сбербанк»'
assert short('Акционерное общество «Альфа»') == 'АО «Альфа»'
assert short('ООО «РАТИБОР') == 'ООО «РАТИБОР»'
assert short('ООО «Ракета»') == 'ООО «Ракета»' and short('Картон Евро Авто') == 'Картон Евро Авто' and short('') == ''
assert zq.customer_name({'customer': 'Общество с ограниченной ответственностью «ГЕОТЕХНОЛОГИЯ СПБ», ИНН 7807039055'}) == \
    'ООО «ГЕОТЕХНОЛОГИЯ СПБ»'
print('OK')
