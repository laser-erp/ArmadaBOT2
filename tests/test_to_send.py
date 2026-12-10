"""7.12: счёт выставлен или нет (bank_pick), отправка оригиналов — календарь/письма → записи бота (sent_sync) и список
«не отправлено» с «одним письмом» (to_send). Без сети. Запуск: python tests/test_to_send.py"""
import asyncio
import json
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from handlers.admin.bank_pick import _has_bill  # noqa: E402

DOCS = {'z1': {'bill': 'b1'}, 't16': {'bill': 'b2'}, 'z9': {'bill': 'b3', 'group': ['z9', 'z8']}, 'z7': {'act': 'a'}}
assert _has_bill(DOCS, 'z1', None) and _has_bill(DOCS, 'zX', 16) and _has_bill(DOCS, 'z8', None)
assert not _has_bill(DOCS, 'z7', None) and not _has_bill(DOCS, 'zY', 99)

import gs.pay_calendar as pc  # noqa: E402
pc.FIRST = 8
HEAD = [[]] * 7
# настоящие строки календаря 07.12: Геотех №81 (L=817, отправлено 03.12), №82 (без L, общий конверт), Мирончук №83/№84
ROWS = HEAD + [
    ['1', '02.12.2026', 'ООО «ГЕОТЕХНОЛОГИЯ СПБ»', '8 400 ₽', 'Условия и форма оплаты: Безналичный расчет', '03.12.2026', '', '', '', 'Ожидает документы', '5', '817', '80204028171025'],
    ['', '02.12.2026', 'ООО «ГЕОТЕХНОЛОГИЯ СПБ»', '8 400 ₽', 'Счёт №82; Условия и форма оплаты', '', '', '', '', 'Ожидает документы', '5', '', ''],
    ['1', '03.12.2026', 'ИП Мирончук Константин Олегович', '9 000 ₽', 'Счёт №83; 9 000р.', '03.12.2026', '', '', '', 'Ожидает документы', '7', '818', '80204028171032'],
    ['1', '04.12.2026', 'ИП Мирончук Константин Олегович', '12 000 ₽', 'Счёт №84; по оригиналу', '', '', '', '', 'Ожидает документы', '7', '819', ''],
    ['1', '27.11.2026', 'ООО «РАТИБОР»', '4 000 ₽', 'Счёт №79; без срока', '', '', '', '27.11.2026', 'Оплачено', '', '809', ''],
]
Z = [''] * 820
for main, tid in ((817, '16'), (818, '19'), (819, '20'), (809, '14')):
    Z[main - 1] = tid
Z[10] = '16'  # старый номер в начале таблицы — берём последнюю строку
bank_store.save('docs', {
    't16': {'bill': 'b', 'bill_no': '81', 'name': 'ООО Геотехнология СПб', 'inn': '7807039055', 'track_id': '16', 'status': 'waiting'},
    'zv18': {'bill': 'b', 'bill_no': '82', 'name': 'ООО «ГЕОТЕХНОЛОГИЯ СПБ»', 'inn': '7807039055', 'track_id': 18, 'status': 'waiting'},
    'zv19': {'bill': 'b', 'bill_no': '83', 'name': 'ИП Мирончук', 'inn': '781141917507', 'track_id': 19, 'status': 'waiting'},
    'zv20': {'bill': 'b', 'bill_no': '84', 'name': 'ИП Мирончук', 'inn': '781141917507', 'track_id': 20, 'status': 'waiting'},
    'zv14': {'bill': 'b', 'bill_no': '79', 'name': 'ООО «РАТИБОР', 'inn': '6685207237', 'track_id': 14, 'status': 'paid'}})
# письмо №16+№18 одним конвертом
lf = os.path.join(tempfile.mkdtemp(), 'l.json')
json.dump({'armada-16': {'track': '80204028171025', 'tids': ['16', '18']}, 'armada-18': {'track': '80204028171025', 'tids': ['16', '18']},
           'armada-19': {'id': 'p1', 'track': '80204028171032', 'tids': ['19']}}, open(lf, 'w'))
import utils.pochta_letters as pl  # noqa: E402
pl.LETTERS = lf
from utils import sent_sync, to_send  # noqa: E402

PUTS = []
done = sent_sync.sync(ROWS, Z, lambda row, what, v: PUTS.append((row, what, v)))
# №82 (строка 9 календаря) — в одном конверте с №81: ему дописали отправку и трек, у №81 (строка 8) всё уже есть
assert PUTS == [(9, 'sent', '2026-12-03'), (9, 'track', '80204028171025')], PUTS
docs = bank_store.load('docs')
assert docs['t16']['docs_sent'] == '2026-12-03' and docs['t16']['track'] == '80204028171025', docs['t16']
assert docs['zv18']['docs_sent'] == '2026-12-03', docs['zv18']  # №82 — общий конверт с №81, своей отметки в календаре нет
assert docs['zv19']['docs_sent'] == '2026-12-03' and not docs['zv20'].get('docs_sent'), docs
assert len([x for x in done if 'отправлено' in x]) == 3 and sent_sync.sync(ROWS, Z) == []  # повтор — без записей и без вызова put
items = to_send.pending()
assert items == [('ИП Мирончук', ['20'])], items
PUT = []
assert 'отправлен вместе с №83' in sent_sync.attach('84', '83', lambda what, v: PUT.append((what, v)) or 30), PUT  # 7.12: №84 в конверте №83
assert PUT == [('sent', '2026-12-03'), ('track', '80204028171032')] and bank_store.load('docs')['zv20']['docs_sent'] == '2026-12-03'
assert to_send.pending() == [] and sent_sync.attach('99', '83') == ''
bank_store.save_doc('zv20', docs_sent='')
items = to_send.pending()
assert items == [('ИП Мирончук', ['20'])], items  # №84 — действительно нигде не отмечен; №79 оплачен
assert '№20' in to_send.text(items) and to_send.text([]) == '✅ Все оригиналы отправлены.'
more = to_send.pending({'a': {'bill': 'b', 'track_id': '83', 'name': 'ИП Мирончук', 'inn': '1'},
                        'b': {'bill': 'b', 'track_id': '84', 'name': 'ИП Мирончук', 'inn': '1'}})
assert more == [('ИП Мирончук', ['83', '84'])] and 'одним письмом' in to_send.text(more)

# 7.12: «конверт оформлен, но не сдан на почте» — письмо есть (id), не «сдано», статуса на почте нет, не оплачено
ready = to_send.unhanded()
assert ready == [('ИП Мирончук', ['19'], '80204028171032')], ready
assert to_send.unhanded(statuses={'80204028171032': 'Принято'}) == []  # есть статус на почте — уже в пути
assert to_send.unhanded(letters={'armada-19': {'id': 'p1', 'track': '80204028171032', 'handed': '2026-12-06'}}) == []
assert 'сдайте на почте' in to_send.text([], ready) and '№19' in to_send.summary_line()

from handlers.admin import to_send_menu as m  # noqa: E402
data = [b.callback_data for row in m.markup(more).inline_keyboard for b in row]
assert data == ['pl_83', 'menu_close'], data  # pl_83 → оформление письма, там «одним письмом (№83, №84)»
OUT = []


class Msg:
    async def answer(self, text, reply_markup=None):
        OUT.append((text, reply_markup))


async def run(f, *a):
    return f(*a)
m.run = run
to_send.pending = lambda docs=None: more
import datetime  # noqa: E402
D7, D20 = datetime.date(2026, 12, 7), datetime.date(2026, 12, 20)
assert m.mates(D7) == [('ИП Мирончук', '84', '83')], m.mates(D7)  # №84 не отправлен, конверт №83 оформлен и ещё у вас
assert m.mates(D20) == []  # прошло больше 5 дней — считаем сданным
from utils import open_letter  # noqa: E402
o = open_letter.open_for('781141917507', D7)
assert o == {'bill_no': '83', 'track': '80204028171032', 'sent': '2026-12-03', 'tids': ['19', '20']}, o  # attach(84) уже записал оба заказа
assert open_letter.open_for('7807039055', D7) is None  # письмо Геотехнологии не из бота (нет id)
open_letter.mark_handed(['19'], D7)  # «✅ Сдал в отделение» — класть больше не предлагаем
assert open_letter.open_for('781141917507', D7) is None and m.mates(D7) == []
from handlers.admin import letter_envelope as le  # noqa: E402
assert le.handed_button(['16', '18']).callback_data == 'plh_16-18'
assert le.add_button({'bill_no': '83', 'sent': '2026-12-03'}, {'bill_no': '84'}).callback_data == 'plad_84_83'
assert 'трек 80204028171032' in le.note({'bill_no': '83', 'sent': '2026-12-03', 'track': '80204028171032'})
sent_sync.sync = lambda rows=None, z=None: []
asyncio.run(m.show(Msg()))
assert '№83, №84' in OUT[-1][0] and OUT[-1][1] is not None
print('OK')
