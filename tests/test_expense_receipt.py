"""16.12: «Внести в расходы» под чеком — бот сам подставляет что купили/сумму/где/дату из чека и спрашивает только
машину и чем платили; фото чека уже есть. /expense и «Ввести вручную» — по-старому. Запуск: python tests/test_expense_receipt.py"""
import asyncio
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from utils import shop_receipt, advance  # noqa: E402
advance.add_spent = lambda d, a, what, car: (SPENT.append((d, a, what, car)) or 5000)
SPENT = []
from handlers.user import expense as ex  # noqa: E402
from handlers.admin import doc_intake as di  # noqa: E402
from utils import zayavka_store as store  # noqa: E402
store.BASE = tempfile.mkdtemp()
ADDED = []
import gs.expenses as gex  # noqa: E402
gex.add_expense = lambda car, name, amount, sup, today=None: (ADDED.append((car, name, amount, sup)) or ('Расходы 277', 12))
ex.get_all_car = lambda db: _aw([types.SimpleNamespace(id=1, number='М277НО198')])
ex.get_car_by_id = lambda db, cid: _aw(types.SimpleNamespace(id=cid, number='М277НО198'))
ex.get_rider_by_user_id = lambda db, uid: _aw(None)  # админ без карточки водителя
ex.choose_menu = lambda uid, db: _aw(None)


async def _aw(v):
    return v


class State:
    def __init__(self):
        self.d, self.st = {}, None

    async def finish(self):
        self.d, self.st = {}, None

    async def set_state(self, s):
        self.st = s

    async def get_data(self):
        return dict(self.d)

    async def update_data(self, **kw):
        self.d.update(kw)

    def proxy(self):
        st = self
        class P:
            async def __aenter__(self_):
                return st.d
            async def __aexit__(self_, *a):
                return False
        return P()


class Msg:
    def __init__(self, uid=1):
        self.from_user = types.SimpleNamespace(id=uid)
        self.ans, self.kb = [], []

    async def answer(self, text, reply_markup=None, **kw):
        self.ans.append(text); self.kb.append(reply_markup)


class Q:
    def __init__(self, data, uid=1):
        self.data, self.from_user, self.message = data, types.SimpleNamespace(id=uid), Msg(uid)

    async def answer(self, *a, **k):
        pass


def kb_data(markup):
    if markup is None:
        return []
    rows = getattr(markup, 'inline_keyboard', None)
    if rows is None:
        try:
            rows = markup['inline_keyboard']
        except Exception:
            return []
    out = []
    for row in rows:
        for b in row:
            out.append(getattr(b, 'callback_data', None) if not isinstance(b, dict) else b.get('callback_data'))
    return out


# 1) контекст чека (как после разбора фото) — кнопка под чеком: только машина → чем платили → запись
src = os.path.join(tempfile.mkdtemp(), 'receipt.jpg')
open(src, 'wb').write(b'jpg')
shop_receipt.save_ctx('z1', {'name': 'Жидкость стеклоомывателя -10, 3,5 л', 'sum': 460,
                             'supplier': 'АЗК 402 «Придорожная», ООО «РН-Северо-Запад»',
                             'date': '16.12.2026 14:50', 'src': src, 'zid': 'z1'}, uid=1)
st = State()
q = Q('expense_start_z1')
asyncio.run(ex.btn_expense(q, st, object()))
assert st.st == 'exp_car', st.st
assert q.message.ans and 'Чек:' in q.message.ans[0] and '460' in q.message.ans[0] and 'стеклоомывател' in q.message.ans[0].lower(), q.message.ans
assert 'АЗК 402' in q.message.ans[0] and '16.12.2026 14:50' in q.message.ans[0], q.message.ans
assert 'exp_car_1' in kb_data(q.message.kb[0]) and 'expense_manual' in kb_data(q.message.kb[0]), kb_data(q.message.kb[0])
assert st.d['exp_ctx']['sum'] == 460

q2 = Q('exp_car_1')
asyncio.run(ex.car_chosen(q2, st, object()))
assert st.st == 'exp_pay' and any('Чем платили' in a for a in q2.message.ans), (st.st, q2.message.ans)

q3 = Q('exp_pay_own')
asyncio.run(ex.pay_chosen(q3, st, object()))
assert ADDED and ADDED[0][0] == 'М277НО198' and ADDED[0][2] == 460, ADDED
assert 'стеклоомывател' in ADDED[0][1].lower() and 'АЗК 402' in ADDED[0][3] and 'свои деньги' in ADDED[0][3], ADDED[0]
assert SPENT and SPENT[0][1] == 460, SPENT
assert any('Записано' in a for a in q3.message.ans), q3.message.ans
assert any(f.endswith('.jpg') for f in os.listdir('files/expenses')), os.listdir('files/expenses')

# 2) «✏️ Ввести вручную» и /expense — старый путь (что купили/сумма/где/фото)
q4 = Q('expense_manual')
asyncio.run(ex.manual(q4, st, object()))
assert any('Выберите машину' in a for a in q4.message.ans) and st.st != 'exp_car', (q4.message.ans, st.st)
q5 = Q('exp_car_1')
asyncio.run(ex.car_chosen(q5, st, object()))
assert any('Что купили' in a for a in q5.message.ans) and st.st == 'exp_name', (q5.message.ans, st.st)

# 3) doc_intake: чек магазина → разбор и кнопка с id чека
sr_calls = []
orig_llm = shop_receipt._llm
shop_receipt._llm = lambda t: {'name': 'Жидкость стеклоомывателя -10, 3,5 л', 'sum': '460.00',
                               'supplier': 'АЗК 402 «Придорожная», ООО «РН-Северо-Запад»', 'date': '16.12.2026 14:50'}
try:
    st6 = State()
    m6 = Msg()
    src6 = os.path.join(tempfile.mkdtemp(), 'r.jpg'); open(src6, 'wb').write(b'jpg')
    asyncio.run(di.route(m6, st6, 'z9', src6, 'Кассовый чек\nФН 123\nРН ККТ 456\nИТОГ =460.00', 'фото', {}))
    assert m6.ans and 'Кассовый чек:' in m6.ans[0] and '460' in m6.ans[0], m6.ans
    assert 'expense_start_z9' in kb_data(m6.kb[0]), kb_data(m6.kb[0])
    assert shop_receipt.get_ctx('z9')['sum'] == 460
    assert st6.d['dk']['receipt']['sum'] == 460
finally:
    shop_receipt._llm = orig_llm

print('ok: расход из чека — без повторного ввода (только машина и чем платили); вручную — как раньше')
