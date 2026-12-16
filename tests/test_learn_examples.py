"""1.12: самообучение без правок — после расчёта заказа прочитанное сравнивается с верным, заявка → образец для
нейросети; расхождения → журнал. Запуск: python tests/test_learn_examples.py"""
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
import gs.gs  # noqa: E402
import gs.sheets  # noqa: E402
from utils import learn_examples as le, zayavka_store as store, learn_log, llm_fields  # noqa: E402

store.BASE = tempfile.mkdtemp()
le.PATH = os.path.join(tempfile.mkdtemp(), 'ex.json')
NOTES = []
learn_log.note = lambda what, details='', files=(): NOTES.append((what, details))
row = [''] * 30
row[5], row[6], row[16] = 'ООО «Ракета»', 'Екатериновка → Новгородская 6', '7 500,00'
gs.gs._book = lambda: None
gs.gs.find_id = lambda i: 816
gs.sheets.main = lambda book: types.SimpleNamespace(row_values=lambda r: list(row))
z = store.new()
store.save(z, track_id=17, text='ЗАКАЗЧИК: ООО «Ракета»\nПаспорт: 0000 000000 выдан\nПогрузка: дер.Екатериновка, ул.Заболонского',
           extra=['Выгрузка: Новгородская 6 Контакт: 89990001122'],
           fields={'customer': 'ООО «Ракета»', 'inn': '9713019667', 'price': 7500, 'nds': '',
                   'load': 'Л.О. дер.Екатериновка, ул.Заболонского', 'unload': 'Новгородская ул., точный адрес и контакт дадут',
                   'read_fields': {'customer': 'ООО «Ракета»', 'price': 7500, 'load': 'Л.О. дер.Екатериновка, ул.Заболонского',
                                   'unload': 'Новгородская ул., точный адрес и контакт дадут'}})
ex = le.check(17)
assert ex['diff'] == ['nds'], ex['diff']  # НДС не прочитал (в заявке «на карту»), остальное верно
assert ex['fields']['price'] == 7500 and ex['fields']['nds'] == 'наличные' and ex['fields']['unload'] == 'Новгородская 6'
assert 'Паспорт' not in ex['text'] and NOTES and 'nds' in NOTES[-1][0], NOTES
assert le.examples_for('9713019667')[0]['track_id'] == '17' and le.examples_for('', 'ООО Ракета')
assert le.examples_for('7800000000') == []
assert le.same('load', 'д. Екатериновка, ул. Заболонского', 'Л.О. дер.Екатериновка, ул.Заболонского')
assert not le.same('unload', 'Шушары', 'Новгородская 6') and le.same('customer', 'Ракета', 'ООО «Ракета»')
# нейросеть с образцами: недостающее — дописывает, расхождение с правилами — «⚠️ проверьте», правила не трогает
SEEN = {}


def fake_ask(text, want, c, examples=()):
    SEEN.update(want=list(want), examples=list(examples))
    return {'unload': 'Шушары', 'price': '7500', 'cargo': 'доски'}


llm_fields._ask, llm_fields._cfg = fake_ask, lambda: ('k', 'f', 'm')
out, used = llm_fields.fill('текст', {'inn': '9713019667', 'load': 'Екатериновка', 'unload': 'Новгородская 6', 'price': 7500})
assert SEEN['examples'] and 'unload' in SEEN['want'] and used == ['cargo'], (SEEN, used)
assert out['unload'] == 'Новгородская 6' and any('Шушары' in d for d in out['doubt']), out
# 16.12 (аудит 3.3): полные формы организаций — как ООО/ИП (поиск образцов и сравнение заказчика)
assert le.norm('Общество с ограниченной ответственностью «Ракета»') == le.norm('ООО «Ракета»') == 'ракета'
assert le.norm('Индивидуальный предприниматель Лунев Алексей') == le.norm('ИП Лунев Алексей')
le._save(le.load() + [{'track_id': '99', 'inn': '', 'customer': 'Общество с ограниченной ответственностью «Ромашка»',
                       'fields': {}, 'diff': []}])
assert [e['track_id'] for e in le.examples_for('', 'ООО «Ромашка»')] == ['99']
assert le.same('customer', 'ООО «Ромашка»', 'Общество с ограниченной ответственностью «Ромашка»')
print('OK')
