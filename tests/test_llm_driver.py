"""1.12: решение «нужно ли водителю» — нейросеть, если ключ есть; иначе/при ошибке — правила."""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.modules['config'] = types.SimpleNamespace()
from utils import llm_driver  # noqa: E402

body = 'Заезд через АЗС, ул. Заболонского\n+79522123194 Виктор Иванович\nСчёт оплатим в пятницу'
what, text = llm_driver.decide(body)  # ключа нет — правила
assert 'адрес' in what and text == body
assert llm_driver.decide('Спасибо, получили') == ([], '')
sys.modules['config'] = types.SimpleNamespace(YANDEX_API_KEY='k', YANDEX_FOLDER='b1g')
llm_driver._ask = lambda b, cfg: {'driver': True, 'text': 'Заезд через АЗС, ул. Заболонского\nВиктор Иванович +79522123194',
                                  'found': ['адрес', 'телефон']}
what, text = llm_driver.decide(body)
assert what == ['адрес', 'телефон'] and 'оплатим' not in text
llm_driver._ask = lambda b, cfg: {'driver': False, 'text': ''}
assert llm_driver.decide(body) == ([], '')


def boom(b, cfg):
    raise RuntimeError('403')


llm_driver._ask = boom  # ключ есть, но Яндекс отказал — правила
assert 'адрес' in llm_driver.decide(body)[0]
print('OK')
