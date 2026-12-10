"""Проверка «Откуда пришёл заказчик» без Telegram и Google: подменённые aiogram, таблица и состояние.
Запуск: python3 tests/test_customer_source.py"""
import asyncio
import sys
import types

# --- заглушки aiogram и keyboard (настоящие ставятся только на сервере) ---
aio = types.ModuleType('aiogram'); aio.Dispatcher = object; aio.Bot = object
disp = types.ModuleType('aiogram.dispatcher'); disp.FSMContext = object
tps = types.ModuleType('aiogram.types')
class _Btn:
    def __init__(self, text, callback_data): self.text, self.callback_data = text, callback_data
class _Markup:
    def __init__(self, **kw): self.rows = []
    def add(self, *b): self.rows.extend(b); return self
tps.InlineKeyboardButton, tps.InlineKeyboardMarkup = _Btn, _Markup
tps.Message = tps.CallbackQuery = object
sys.modules.update({'aiogram': aio, 'aiogram.dispatcher': disp, 'aiogram.types': tps})
kb = types.ModuleType('keyboard.key_admin'); kb.nds_menu = lambda: 'NDS'
sys.modules['keyboard.key_admin'] = kb
sys.modules['keyboard'] = types.ModuleType('keyboard')
# 25.11: ставка из заявки (handlers/admin/order_zayavka.pay_prompt) — здесь заявки нет, как раньше: «вариант оплаты»
oz = types.ModuleType('handlers.admin.order_zayavka')
async def _pay_prompt(message, state, head=''):
    await message.answer(head + 'Выберите вариант оплаты', reply_markup='NDS')
oz.pay_prompt = _pay_prompt
sys.modules['handlers.admin.order_zayavka'] = oz

# --- подменённая таблица ---
class WS:
    def __init__(self): self.rows = [['Заказчик', 'Откуда пришёл', 'Первый заказ', 'Кто записал'], ['ООО «Келле»', 'Знакомые', '01.01.2023', '']]
    def get_all_values(self): return self.rows
    def col_values(self, c): return [r[0] for r in self.rows]
    def update(self, a1, vals):
        n = int(a1[1:]); 
        while len(self.rows) < n: self.rows.append([])
        self.rows[n - 1] = vals[0]
ws = WS()
class Book:
    def worksheet(self, name): return ws
gsmod = types.ModuleType('gs.gs'); gsmod._book = lambda: Book()
sys.modules['gs.gs'] = gsmod
sys.path.insert(0, '.')

from gs import customers as C  # noqa: E402
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location('customer_source', 'handlers/admin/customer_source.py')
H = importlib.util.module_from_spec(_spec)
ub = types.ModuleType('utils.busy')
async def _run(fn, *a, **k): return fn(*a, **k)
ub.run = _run
sys.modules['utils.busy'] = ub
_spec.loader.exec_module(H)

assert C.norm(' ООО «Келле» ') == 'келле'
assert C.norm('ИП Суворов Д.Г.') == 'суворов д.г.'
assert C.find_source('келле') == 'Знакомые'
assert C.find_source('Новый клиент') is None

class State:
    def __init__(self): self.d = {}; self.state = None
    async def set_state(self, s): self.state = s
    async def reset_state(self, with_data=True): self.state = None
    def proxy(self):
        st = self
        class P:
            async def __aenter__(s): return st.d
            async def __aexit__(s, *a): return False
        return P()
class Msg:
    def __init__(self, text): self.text, self.out = text, []; self.from_user = types.SimpleNamespace(full_name='Евгений')
    async def answer(self, text, reply_markup=None): self.out.append((text, reply_markup))
class Q:
    def __init__(self, data, msg): self.data, self.message = data, msg; self.from_user = types.SimpleNamespace(full_name='Евгений')

async def main():
    st = State(); m = Msg('Келле')
    await H.ask_source_or_pay(m, st)
    assert m.out[-1] == ('Выберите вариант оплаты', 'NDS'), m.out   # знакомый — сразу к оплате
    st = State(); m = Msg('Василий Авито')
    await H.ask_source_or_pay(m, st)
    assert 'Откуда он пришёл' in m.out[-1][0] and len(m.out[-1][1].rows) == 6
    await H.source_chosen(Q('custsrc_0', m), st)
    assert ws.rows[-1][:2] == ['Василий Авито', 'Авито'] and ws.rows[-1][3] == 'Евгений', ws.rows
    assert m.out[-1] == ('Заказчик: Василий Авито\nВыберите вариант оплаты', 'NDS') and st.state is None, (m.out, st.state)
    # 24.11: «АТИ» текстом в ответ на «Откуда пришёл?» — это источник, а не новый заказчик
    st = State(); m = Msg('ИП Мирончук')
    await H.ask_source_or_pay(m, st)
    assert st.state == 'wait_source'
    await H.source_text(Msg('бла-бла'), st)
    assert st.state == 'wait_source' and st.d['customer'] == 'ИП Мирончук'
    m3 = Msg('АТИ')
    await H.source_text(m3, st)
    assert ws.rows[-1][:2] == ['ИП Мирончук', 'Биржа / ТК'] and st.d['customer'] == 'ИП Мирончук', (ws.rows, st.d)
    assert m3.out[-1][0].startswith('Заказчик: ИП Мирончук') and st.state is None
    assert H.source_from_text('с авито') == 'Авито' and H.source_from_text('Не помню') == 'Не помню'
    m2 = Msg('василий  авито')
    await H.ask_source_or_pay(m2, State())
    assert m2.out[-1][0] == 'Выберите вариант оплаты'   # второй раз не спрашивает
    print('test_customer_source: OK')

asyncio.run(main())
from gs.customers import same  # 30.11: ИП — по фамилии и инициалам
assert same('ИП Мирончук', 'ИП Мирончук Константин Олегович') and same('ИП Мирончук К.О.', 'ИП Мирончук Константин Олегович')
assert not same('ИП Мирончук К.А.', 'ИП Мирончук Константин Олегович') and not same('ООО Ромашка', 'ООО Ромашка Сервис')
print('same: OK')
