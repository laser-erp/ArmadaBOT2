"""9.12: «📧 Отправить заказчику» → «Счёт / Акт / Документы водителя / Всё сразу»: выбор кнопками, потом «Выбрано: …».
Запуск: python tests/test_bank_choose.py"""
import asyncio
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='')
sys.modules['config'] = cfg
import gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store
bank_store.BASE = tempfile.mkdtemp()
work = tempfile.mkdtemp()
os.chdir(work)
os.makedirs('files/77')
for f in ('1.jpg', '2.jpg', '3.jpg'):
    open(f'files/77/{f}', 'wb').write(b'x')
from handlers.admin import bank_choose as bc, bank_mail

bank_store.save('docs', {'k1': {'bill': 'B', 'act': 'A', 'bill_no': '77', 'name': 'ООО Ромашка', 'inn': '7801234567', 'track_id': 77}})
bank_mail.address_for = lambda key, doc: 'buh@romashka.ru'
import utils.mailer as mailer
mailer.enabled = lambda: True
mailer.settings = lambda *a: ('x', 'info@armada.sx')


class State:
    def __init__(self): self.d = {}
    async def get_data(self): return dict(self.d)
    async def update_data(self, **kw): self.d.update(kw)


SENT, DELETED, EDITED = [], [], []


class Bot:
    async def delete_message(self, chat, mid): DELETED.append(mid)


class Msg:
    chat = types.SimpleNamespace(id=1)
    bot = Bot()
    n = 0

    async def answer(self, text, reply_markup=None, **kw):
        Msg.n += 1
        SENT.append((text, reply_markup))
        return types.SimpleNamespace(message_id=Msg.n)

    async def edit_reply_markup(self, reply_markup=None): EDITED.append(reply_markup)


class Q:
    def __init__(self, data): self.data, self.message = data, Msg()
    async def answer(self, *a, **k): pass


def labels(m): return [b.text for r in m.inline_keyboard for b in r]


def cbs(m): return [b.callback_data for r in m.inline_keyboard for b in r]


st = State()
asyncio.run(bc.screen(Msg(), 'k1', st))
text, kb = SENT[-1]
assert text.startswith('📤 Отправить письмом ООО Ромашка?') and 'Счёт и акт уже сформированы' in text and labels(kb)[:3] == ['⬜ 🧾 Счёт №77', '⬜ 📄 Акт №77', '⬜ 📎 Документы водителя (3)'], labels(kb)
assert '⬜ ☑️ Всё сразу' in labels(kb) and 'bkq_b_k1' in cbs(kb)
assert 'bkp_k_k1' in cbs(kb) and any('Уже отправил сам' in x for x in labels(kb))  # 16.12: отметить без отправки

asyncio.run(bc.press(Q('bkq_a_k1'), st))   # только акт
assert SENT[-1][0] == 'Выбрано: Акт №77', SENT[-1][0]
assert 'bkmto_c_k1' in cbs(SENT[-1][1]) and 'Отправить на buh@romashka.ru' in ' '.join(labels(SENT[-1][1]))
assert labels(EDITED[-1])[1] == '✅ 📄 Акт №77'
assert (st.d['bkm_sel']['k1']) == ['act']

asyncio.run(bc.press(Q('bkq_d_k1'), st))   # + документы водителя
assert SENT[-1][0] == 'Выбрано: Акт №77, Документы водителя (3 файла)', SENT[-1][0]
assert DELETED  # прежнее «Выбрано» убрано, новое — ниже
asyncio.run(bc.press(Q('bkq_x_k1'), st))   # всё сразу
assert SENT[-1][0] == 'Выбрано: Счёт №77, Акт №77, Документы водителя (3 файла)', SENT[-1][0]
assert len(st.d['bkm_sel']['k1']) == 5
asyncio.run(bc.press(Q('bkq_x_k1'), st))   # ещё раз — снять всё
assert SENT[-1][0].startswith('Пока ничего не выбрано') and 'bkmto_c_k1' not in cbs(SENT[-1][1]), SENT[-1]
asyncio.run(bc.press(Q('bkq_b_k1'), st))   # только счёт
assert SENT[-1][0] == 'Выбрано: Счёт №77' and st.d['bkm_sel']['k1'] == ['bill']
assert bc._files(1) == 'файл' and bc._files(3) == 'файла' and bc._files(5) == 'файлов' and bc._files(11) == 'файлов'
print('OK')
