"""«/voditel»: недостающее ВУ/СНИЛС пишем в карточку Армады, при ошибке — в старый файл бота.
Без aiogram/сети: модуль хендлера загружен с заглушками. Запуск: python tests/test_driver_docs_voditel.py"""
import asyncio
import importlib.util
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

aiogram = types.ModuleType('aiogram')
aiogram.Dispatcher = object
adpkg = types.ModuleType('aiogram.dispatcher')
adpkg.FSMContext = object
atypes = types.ModuleType('aiogram.types')
atypes.Message = object
sys.modules.update({'aiogram': aiogram, 'aiogram.dispatcher': adpkg, 'aiogram.types': atypes})
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], GS_macros='', GS_table='')
sys.modules['config'] = cfg

spec = importlib.util.spec_from_file_location('driver_docs_under_test',
                                              os.path.join(ROOT, 'handlers', 'admin', 'driver_docs.py'))
DD = importlib.util.module_from_spec(spec)
spec.loader.exec_module(DD)

from utils import armada_sync, bank_store  # noqa: E402

TMP = tempfile.mkdtemp()
bank_store.BASE = os.path.join(TMP, 'bank')
bank_store.save('armada_sync', {'enabled': True, 'url': 'http://x', 'login': 'l', 'pin': 'p', 'spaceId': 'sp1'})
DRIVER = {'id': 'd1', 'spaceId': 'sp1', 'companyId': 'c1', 'name': 'Наволоцкий Е.Н.',
          'phone': '+79650730002', 'licenseNo': '', 'licenseIssuedAt': '', 'snils': ''}
PATCHES, MODE = [], {'write': 'ok'}


def fake_call(method, path, body=None):
    if method == 'GET' and path == '/admin/super/spaces/sp1/state':
        return {'payload': {'drivers': [DRIVER]}}
    if method == 'PATCH' and path.startswith('/drivers/'):
        PATCHES.append(body['driver'])
        if MODE['write'] == 'error':
            raise RuntimeError('boom')
        return {'rev': 2}
    raise AssertionError((method, path))


armada_sync._call = fake_call


class Msg:
    def __init__(self, text):
        self.text = text
        self.answers = []
        self.from_user = types.SimpleNamespace(id=1)

    async def answer(self, text, **kw):
        self.answers.append(text)

    async def delete(self):
        pass


class State:
    def __init__(self, data):
        self.data, self.finished = data, False

    async def get_data(self):
        return self.data

    async def finish(self):
        self.finished = True


# 1. В Армаде пусто: строка целиком → PATCH licenseNo/licenseIssuedAt/snils + запасной файл бота
DD.bank_store.save('driver_docs', {'Наволоцкий Е.Н.': {'passport': '/old-passport.jpg'}})
msg = Msg('Наволоцкий Е.Н.; 51 27 115630 от 27.08.2016; 123-456-789 00')
st = State({'drv_name': 'Наволоцкий Е.Н.', 'drv_need_vu': True, 'drv_need_snils': True})
asyncio.run(DD.got(msg, st))
assert PATCHES == [{'id': 'd1', 'spaceId': 'sp1', 'companyId': 'c1', 'licenseNo': '51 27 115630',
                    'licenseIssuedAt': '27.08.2016', 'snils': '123-456-789 00'}], PATCHES
assert st.finished and 'Сохранил в Армаду' in msg.answers[-1], msg.answers
rec = (bank_store.load('driver_docs') or {})['Наволоцкий Е.Н.']
assert rec['vu'] == '51 27 115630 от 27.08.2016' and rec['snils'] == '123-456-789 00'
assert rec['passport'] == '/old-passport.jpg'  # старый файл не потерян

# 2. Нужен только СНИЛС: ВУ из Армады не затираем
PATCHES.clear()
msg = Msg('111-222-333 44')
st = State({'drv_name': 'Наволоцкий Е.Н.', 'drv_need_vu': False, 'drv_need_snils': True})
asyncio.run(DD.got(msg, st))
assert PATCHES == [{'id': 'd1', 'spaceId': 'sp1', 'companyId': 'c1', 'snils': '111-222-333 44'}], PATCHES

# 3. Ошибка Армады: ввод не теряется, сохраняем в старый файл и сообщаем
PATCHES.clear()
MODE['write'] = 'error'
msg = Msg('222-333-444 55')
st = State({'drv_name': 'Наволоцкий Е.Н.', 'drv_need_vu': False, 'drv_need_snils': True})
asyncio.run(DD.got(msg, st))
assert PATCHES and 'В Армаду не записал' in msg.answers[-1], msg.answers
assert (bank_store.load('driver_docs') or {})['Наволоцкий Е.Н.']['snils'] == '222-333-444 55'

# 4. Нет цели / нет ФИО → старый формат строки; без ФИО не сохраняем
msg = Msg('без точек с запятой')
st = State({'drv_name': '', 'drv_need_vu': True, 'drv_need_snils': True})
asyncio.run(DD.got(msg, st))
assert not st.finished and 'Не разобрал' in msg.answers[-1], msg.answers

print('ok: /voditel пишет ВУ/СНИЛС в Армаду, не затирает полное и не теряет ввод при ошибке')
