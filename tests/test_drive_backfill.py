"""8.12: /drive — догрузить документы водителей на Диск. Без сети. Запуск: python tests/test_drive_backfill.py"""
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(tempfile.mkdtemp())
for tid, names in (('21', ['1.jpg', '2.jpg']), ('20', ['a.pdf']), ('19', []), ('bank', ['x'])):
    os.makedirs(f'files/{tid}')
    for n in names:
        open(f'files/{tid}/{n}', 'wb').write(b'x')
AA = [''] * 30
AA[21] = '=ГИПЕРССЫЛКА("Нет"; "Документы")'  # заказ 21: ссылки нет («Нет»)
AA[20] = '=ГИПЕРССЫЛКА("https://drive.google.com/drive/u/0/folders/F1"; "Документы")'  # заказ 20: уже есть
gs = types.ModuleType('gs')
gsgs = types.ModuleType('gs.gs')
gsgs._book = lambda: None
gsgs.find_id = lambda tid: int(tid) + 1
WRITES = []
gsgs.write_document = lambda tid, link: WRITES.append((tid, link))
sheets = types.ModuleType('gs.sheets')
sheets.main = lambda book: types.SimpleNamespace(col_values=lambda n, value_render_option=None: AA)
drive = types.ModuleType('gs.drive')
UP = []
drive.create_folder = lambda name: 'FOLDER' + name
drive.upload_file = lambda path, fid: UP.append((path, fid))
for name, mod in (('gs', gs), ('gs.gs', gsgs), ('gs.sheets', sheets), ('gs.drive', drive)):
    sys.modules[name] = mod
from utils import drive_backfill as db  # noqa: E402

assert db.orders_without_link() == [('21', ['1.jpg', '2.jpg'])], db.orders_without_link()  # №20 уже с ссылкой, №19 пустой, bank — не заказ
done, err = db.backfill()
assert done == ['№21: 2 файл.'] and err == '' and WRITES == [('21', 'https://drive.google.com/drive/u/0/folders/FOLDER21')]
assert UP == [('files/21/1.jpg', 'FOLDER21'), ('files/21/2.jpg', 'FOLDER21')], UP


def bad(name):
    raise RuntimeError('File not found: 1LKcc8')
drive.create_folder = bad
done, err = db.backfill()
assert done == [] and 'File not found' in err and 'заказ №21' in err, (done, err)  # без доступа — остановка с причиной
print('OK')
