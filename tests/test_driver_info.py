"""1.12: данные для водителя в ответе заказчика — есть (кнопка) / нет (без кнопки)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.driver_info import for_driver  # noqa: E402

raketa = ('Пилорама заезд через заправку\n\nАЗС\nЛенинградская область, Всеволожский район, деревня Екатериновка, '
          'улица Заболонского\nhttps://yandex.ru/navi/org/azs/63289577817\n\n+79522123194\n'
          'Виктор Иванович сказать от Сергея на новгородскую\n\nКонтакт и ТТН даст')
got = for_driver(raketa)
assert {'адрес', 'телефон', 'карта', 'заезд', 'документы', 'контакт'} <= set(got), got
assert for_driver('Спасибо, документы получили.') == []
assert for_driver('Счёт оплатим в пятницу') == []
assert for_driver('Звоните на выгрузке Инне +7 988 323-90-35') != []
print('OK')
