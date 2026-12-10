"""30.11: нейросеть Яндекса добирает только пустые пункты заявки; паспорт не уходит; без ключа — ничего. Без сети."""
import datetime
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import llm_fields as lf  # noqa: E402

sent = {}


class Resp:
    def raise_for_status(self):
        pass

    def json(self):
        ans = ('Вот: {"date": "01.12.2026", "time": "9:00", "load": "СПб, Головнина 11", "price": "8 400 руб", '
               '"inn": "7802655283", "customer": "ООО Ромашка", "nds": "без НДС"}')
        return {'result': {'alternatives': [{'message': {'text': ans}}]}}


def post(url, json=None, timeout=None, headers=None):
    sent.update(url=url, body=json, headers=headers)
    return Resp()


sys.modules['requests'] = types.SimpleNamespace(post=post)
text = 'Заявка\nПаспортные данные:\n4708 000000, выдан УФМС 16.07.2008\nАдрес погрузки: ...'

# без ключа — поля как были, запроса нет
sys.modules['config'] = types.SimpleNamespace()
assert lf.fill(text, {'load': 'X'}) == ({'load': 'X'}, []) and not sent

sys.modules['config'] = types.SimpleNamespace(YANDEX_API_KEY='k', YANDEX_FOLDER='b1g')
out, used = lf.fill(text, {'load': 'Правила нашли', 'customer': 'ООО «Заказчик»'})
assert out['load'] == 'Правила нашли' and out['customer'] == 'ООО «Заказчик»'  # найденное правилами не трогаем
assert out['date'] == datetime.date(2026, 12, 1) and out['time'] == '09:00' and out['price'] == 8400
assert 'inn' not in out  # ИНН «Армады» — не заказчик
assert set(used) == {'date', 'time', 'price', 'nds'}, used
assert '4708' not in sent['body']['messages'][1]['text']  # паспорт не уходит
assert sent['headers']['Authorization'] == 'Api-Key k' and sent['body']['modelUri'] == 'gpt://b1g/yandexgpt/latest'
print('OK')

# 30.11: zayavka_read.read зовёт нейросеть только для заявки (не для акта/счёта)
from utils import zayavka_read as zr  # noqa: E402
calls = []
lf_fill = lf.fill
lf.fill = lambda t, f: (calls.append(t), (f, []))[1]
zr._read = lambda p: ('АКТ № 5 от 01.12.2026 оказанных услуг', 'pdf', {})
zr.read('/x/akt.pdf')
assert not calls, 'акт не должен уходить в нейросеть'
zr._read = lambda p: ('Договор-заявка на перевозку груза № 1', 'pdf', {})
zr.read('/x/z.pdf')
assert len(calls) == 1
lf.fill = lf_fill
print('OK только заявки')
