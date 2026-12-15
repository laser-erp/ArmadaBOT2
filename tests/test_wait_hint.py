"""15.12 (Евгений): если бот ждёт ввода, нажатие любой кнопки должно отвечать, чего он ждёт.
Проверяем: подсказки по состояниям, ответ-ловушка (не обработанная кнопка), меню в покое, порядок регистрации.
Запуск: python tests/test_wait_hint.py"""
import asyncio
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# как в test_loading_guard: без config.py в репозитории — заглушка конфига; gspread в тесте не нужен
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from handlers.user import wait_hint as wh  # noqa: E402


class Msg:
    def __init__(self):
        self.sent = []

    async def answer(self, text, **kw):
        self.sent.append((text, kw))


class Query:
    def __init__(self, uid=5803525583):
        self.from_user = types.SimpleNamespace(id=uid)
        self.message = Msg()
        self.answered = 0

    async def answer(self, *a, **kw):
        self.answered += 1


class State:
    def __init__(self, st=None):
        self._st = st

    async def get_state(self):
        return self._st


# 1. Подсказки: ключевые шаги водителя говорят, чего ждёт бот
cases = {
    'wait_mileage_order': 'одометр',
    'mileage_to_track': 'маршрут',
    'wait_odometr': 'одометр',
    'wait_price_oil': 'литра топлива',
    'wait_liters': 'литров',
    'wait_unload_remarks': 'замечания',
    'unload_edit_time': 'время',
    'wait_document': 'фото',
}
for st, word in cases.items():
    h = wh.hint_for(st)
    assert h and word in h.lower(), (st, h)

# 2. Неизвестное состояние ввода — общая подсказка, пустое — ничего не ждём
assert wh.hint_for('') == ''
assert 'ждёт от вас ответ' in wh.hint_for('some_wait_state')
assert 'заявк' in wh.hint_for('zv_edit').lower()
assert 'карт' in wh.hint_for('bk_amount').lower()

# 3. Ловушка: состояние ожидания → отвечает, чего ждёт, и гасит «часики»
q = Query()
asyncio.run(wh.fallback(q, State('mileage_to_track'), None))
assert q.answered == 1 and q.message.sent, 'должен ответить на callback и прислать подсказку'
t = q.message.sent[0][0]
assert 'Жду маршрут' in t and 'Меню' in t, t

# 4. Покоящееся состояние → показывает меню
import utils.service as svc  # noqa: E402


async def fake_menu(uid, db):
    return 'МЕНЮ'


svc.choose_menu = fake_menu
q2 = Query()
asyncio.run(wh.fallback(q2, State(None), None))
t2, kw2 = q2.message.sent[0]
assert 'ничего не ждёт' in t2 and kw2.get('reply_markup') == 'МЕНЮ', (t2, kw2)

# 5. Ловушка зарегистрирована последней в register_user (после всех шагов)
src = open(os.path.join(ROOT, 'handlers/user/__init__.py'), encoding='utf-8').read()
regs = [l.strip() for l in src.splitlines() if l.strip().startswith('register_')]
assert regs and regs[-1].startswith('register_wait_hint'), regs[-3:]

print('ok: при ожидании ввода любая необработанная кнопка отвечает, чего ждёт бот; в покое — показывает меню')
