"""Файлы к заказу: документ сохраняется с безопасным именем, фото сразу после вопроса принимается (Евгений 30.11).
Запуск: python tests/test_order_files.py"""
import asyncio
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
# модуль грузим по пути, минуя handlers/user/__init__ (он тянет Google и config.py)
import importlib.util  # noqa: E402
kb = types.ModuleType('keyboard.key_user')
kb.close_order = lambda *a, **kw: 'KB'
sys.modules['keyboard.key_user'] = kb
spec = importlib.util.spec_from_file_location('order_files', os.path.join(ROOT, 'handlers', 'user', 'order_files.py'))
of = importlib.util.module_from_spec(spec)
spec.loader.exec_module(of)

os.chdir(tempfile.mkdtemp())
saved, answers = [], []


class Obj:
    def __init__(self, uid, file_name=None):
        self.file_unique_id, self.file_name = uid, file_name

    async def download(self, destination_file):
        saved.append(destination_file)


class Msg:
    def __init__(self, ctype, **kw):
        self.content_type, self.text = ctype, None
        self.__dict__.update(kw)

    async def answer(self, text, reply_markup=None):
        answers.append((text, reply_markup))


class Proxy:
    def __init__(self, d):
        self.d = d

    async def __aenter__(self):
        return self.d

    async def __aexit__(self, *a):
        return False


class State:
    def __init__(self):
        self.data, self.st = {'track_id': 7}, 'ask_document'

    def proxy(self):
        return Proxy(self.data)

    async def set_state(self, s):
        self.st = s

    async def get_state(self):
        return self.st


run = asyncio.run
# имя документа: расширение берётся из file_name, пути отбрасываются
assert of.safe_name(Msg('document', document=Obj('AB1', 'акт.PDF')))[1] == 'AB1.pdf'
assert of.safe_name(Msg('document', document=Obj('AB2', '../../etc/passwd')))[1] == 'AB2.bin'
assert of.safe_name(Msg('document', document=Obj('AB3', None)))[1] == 'AB3.bin'
assert of.safe_name(Msg('document', document=Obj('AB4', 'a/b\\c.docx')))[1] == 'AB4.docx'
assert of.safe_name(Msg('photo', photo=[Obj('S'), Obj('BIG')]))[1] == 'BIG.jpg'
# фото сразу после вопроса: сохранено в files/7/, состояние wait_document, ответ с кнопками
st = State()
run(of.early_file(Msg('photo', photo=[Obj('S'), Obj('BIG')]), st))
assert saved == ['files/7/BIG.jpg'] and st.st == 'wait_document' and st.data['track_id'] == 7
assert answers[-1][0].startswith('Файл прикреплён') and answers[-1][1] is not None
run(of.early_file(Msg('document', document=Obj('D1', 'x.docx')), st))
assert saved[-1] == 'files/7/D1.docx'
# текст: подсказка, команда — молчим
st2 = State()
run(of.hint(Msg('text', text='привет'), st2))
assert answers[-1][0] == of.HINT
n = len(answers)
run(of.hint(Msg('text', text='/start'), st2))
assert len(answers) == n
print('OK')
