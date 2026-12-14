"""✉️ Почта заказчика: «Не знаю почту» → «➕ Указать почту» → запрос реквизитов/адреса/карточки.
И ФНС: недостающее о заказчике подтягивается как «Загрузить» в АРМАДЕ. Без реальной почты и сети.
Запуск: python tests/test_mail_add.py"""
import asyncio
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='',
                    ARMADA_API_BASE='https://staging.app.armada.sx/armada-api')
sys.modules['config'] = cfg
import gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, zayavka_store as store
store.BASE = tempfile.mkdtemp(); bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None
bank_store.refresh_client = lambda inn, name='': bank_store.client(inn)
from aiogram.types import InlineKeyboardMarkup
from utils import fns_lookup, zayavka_req
from handlers.admin import req_ask, post_addr, card_request, mail_add


class Msg:
    def __init__(self, text=''):
        self.text = text
        self.out = []

    async def answer(self, text, reply_markup=None):
        self.out.append((text, reply_markup))

    async def edit_reply_markup(self, reply_markup=None):
        pass


def Q(data, msg=None):
    return types.SimpleNamespace(data=data, message=msg or Msg())


class St:
    def __init__(self):
        self.d = {}
        self.state = None

    async def get_data(self):
        return dict(self.d)

    async def update_data(self, **kw):
        self.d.update(kw)

    async def set_state(self, s):
        self.state = s

    async def reset_state(self, with_data=False):
        self.state = None
        if with_data:
            self.d = {}


def btns(markup):
    return [b.callback_data or b.text for r in (markup.inline_keyboard if markup else []) for b in r]


INN = '7814717600'
bank_store.save_client(INN, name='ООО «Артдекор»')
zid0 = store.new()
store.save(zid0, text='Заявка', fields={'inn': INN, 'customer': 'ООО «Артдекор»'})

# 1) «Запросить реквизиты», почты нет → не тупик, а кнопка «Указать почту заказчика»
msg = Msg(); st = St()
asyncio.run(req_ask.ask(Q(f'rq_{zid0}', msg), st))
text, mk = msg.out[-1]
assert 'Не знаю почту заказчика. Укажите её' in text, text
assert 'ma_rq' in btns(mk), btns(mk)

# 2) нажали «Указать почту» → просит e-mail; плохая почта — переспрашивает; хорошая — в карточку и запрос уходит
msg2 = Msg(); asyncio.run(mail_add.open_cb(Q('ma_rq', msg2), st))
assert st.state == 'ma_email', st.state
assert 'Напишите почту заказчика' in msg2.out[-1][0], msg2.out[-1][0]
bad = Msg('не-почта'); asyncio.run(mail_add.got_email(bad, st))
assert 'Не похоже на почту' in bad.out[-1][0] and st.state == 'ma_email'
calls = []
_orig_send = req_ask.send
req_ask.send = lambda inn, name, o: calls.append((inn, name, o))
ok = Msg('info@artdekor.ru'); asyncio.run(mail_add.got_email(ok, st))
req_ask.send = _orig_send
assert bank_store.client(INN).get('email') == 'info@artdekor.ru'
assert calls and calls[0][0] == INN and calls[0][2]['to'] == 'info@artdekor.ru', calls
assert 'Запросил реквизиты у info@artdekor.ru' in ok.out[-1][0], ok.out[-1][0]
assert st.state is None

# 3) почта уже есть → в «Куда написать?» кнопка «Другая почта», а в карточке заявки кнопки «Почта» нет
bank_store.save_client('7814717602', name='ООО Тест')
assert 'ma_card' in btns(mail_add.add(InlineKeyboardMarkup(), '7814717602'))
assert 'ma_card' not in btns(mail_add.add(InlineKeyboardMarkup(), INN))

# 4) запрос почтового адреса: без почты — та же кнопка, после ввода — письмо уходит
INN2 = '7814717603'
bank_store.save_client(INN2, name='ООО Адрес')
st2 = St(); st2.d = {'pa': {'inn': INN2, 'opts': []}}
m4 = Msg(); asyncio.run(post_addr.ask(types.SimpleNamespace(data=f'pa_{INN2}_', message=m4), st2))
assert 'Укажите её' in m4.out[-1][0] and 'ma_pa' in btns(m4.out[-1][1]), m4.out[-1]
m5 = Msg(); asyncio.run(mail_add.open_cb(Q('ma_pa', m5), st2))
pcalls = []
_ps = post_addr.send; post_addr.send = lambda inn, o: pcalls.append((inn, o))
m6 = Msg('post@test.ru'); asyncio.run(mail_add.got_email(m6, st2))
post_addr.send = _ps
assert pcalls and pcalls[0][1]['to'] == 'post@test.ru' and 'Запросил почтовый адрес' in m6.out[-1][0], m6.out[-1][0]

# 5) карточка предприятия (/kartochka): без почты — кнопка; после ввода — письмо уходит
INN3 = '7814717604'
bank_store.save_client(INN3, name='ООО Карточка')
st3 = St(); st3.d = {'kc': {'inn': INN3, 'opts': []}}
m7 = Msg(); asyncio.run(card_request.who(Q(f'kc_{INN3}', m7), st3))
assert 'ma_kc' in btns(m7.out[-1][1]) and 'Укажите её' in m7.out[-1][0], m7.out[-1]
m8 = Msg(); asyncio.run(mail_add.open_cb(Q('ma_kc', m8), st3))
kcalls = []
_ks = card_request.send; card_request.send = lambda inn, o: kcalls.append((inn, o))
m9 = Msg('card@test.ru'); asyncio.run(mail_add.got_email(m9, st3))
card_request.send = _ks
assert kcalls and kcalls[0][1]['to'] == 'card@test.ru' and 'Запросил карточку предприятия' in m9.out[-1][0]

# 6) из карточки заявки: «➕ Почта заказчика» → почта в карточку → кнопки «что запросить»
INN4 = '7814717605'
bank_store.save_client(INN4, name='ООО Новая')
zid = store.new()
store.save(zid, text='Заявка', fields={'inn': INN4, 'customer': 'ООО Новая'})
st4 = St(); st4.d = {'zv': zid}
m10 = Msg(); asyncio.run(mail_add.open_cb(Q('ma_card', m10), st4))
assert 'Напишите почту заказчика ООО Новая' in m10.out[-1][0]
m11 = Msg('new@test.ru'); asyncio.run(mail_add.got_email(m11, st4))
assert bank_store.client(INN4).get('email') == 'new@test.ru'
assert f'rq_{zid}' in btns(m11.out[-1][1]), btns(m11.out[-1][1])

# 7) ФНС: lookup по ИНН (как «Загрузить» в АРМАДЕ) и дозаполнение карточки
INN5 = '7814717606'
bank_store.save_client(INN5, name='')


class Resp:
    def __init__(self, data):
        self._d = data
        self.content = b'x'

    def json(self):
        return self._d


seen = []


def fake_post(url, json=None, timeout=None):
    seen.append((url, json))
    return Resp({'ok': True, 'party': {'name': 'ООО «Ромашка»', 'inn': INN5, 'ogrn': '1234567890123',
                                       'kpp': '780501001', 'address': '197348, Санкт-Петербург, ул. Тестовая, 1'}})


_orig_post = fns_lookup.requests.post
fns_lookup.requests.post = fake_post
p = fns_lookup.lookup(INN5)
assert p and p['name'] == 'ООО «Ромашка»', p
assert seen and seen[0][0].endswith('/public/inn-lookup') and seen[0][1] == {'inn': INN5}, seen
got = zayavka_req.enrich(INN5)
assert 'наименование' in got and 'КПП' in got and 'юр. адрес' in got, got
c = bank_store.client(INN5)
assert c['name'] == 'ООО «Ромашка»' and c['req']['kpp'] == '780501001'
assert c['req']['legalAddress'].startswith('197348') and c['req']['ogrn'] == '1234567890123'
n = len(seen)
assert zayavka_req.enrich(INN5) == [] and len(seen) == n, 'повторно в ФНС не ходим'
assert 'юр. адрес' not in zayavka_req.lack_list(INN5) and 'КПП' not in zayavka_req.lack_list(INN5)
assert fns_lookup.lookup('123') is None
fns_lookup.requests.post = lambda *a, **k: Resp({'ok': False})
assert zayavka_req.enrich('7814717607') == []  # не нашли/нет ключа — молча, заявку не ломаем
fns_lookup.requests.post = _orig_post

print('test_mail_add: OK')
