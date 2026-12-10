"""8.12: фото ТрН, приложенные водителем (files/<заказ>/), идут в письмо со счётом сами. Запуск: python tests/test_driver_files.py"""
import ast
import os
import sys
import tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = open(os.path.join(ROOT, 'handlers/admin/bank_sel.py'), encoding='utf-8').read()
fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == 'driver_files')
ns = {'os': os}
exec(compile(ast.Module([fn], []), 'bm', 'exec'), ns)
os.chdir(tempfile.mkdtemp())
os.makedirs('files/21')
os.makedirs('files/bank')
for name in ('2.jpg', '1.pdf'):
    open(f'files/21/{name}', 'wb').write(b'x')
f = ns['driver_files']
assert f({'track_id': 21}) == ['files/21/1.pdf', 'files/21/2.jpg'], f({'track_id': 21})
assert f({'track_id': '21'}) and f({'track_id': 99}) == [] and f({}) == [] and f({'track_id': 'bank'}) == []
# выбор файлов (☑️): по умолчанию всё; сняли — не отправляем
fn2 = [n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name in ('items', 'chosen')]
exec(compile(ast.Module(fn2, []), 'bs', 'exec'), ns)
its = ns['items']({'bill': 'b', 'act': 'a', 'bill_no': '85'}, ['files/21/1.pdf'], ['m/1.jpg'])
ids = [i for i, _ in its]
assert ids == ['bill', 'act', 'files/21/1.pdf', 'm/1.jpg'] and its[0][1] == 'Счёт №85'
assert ns['chosen']({}, 'k', ids) == ids  # нет выбора — всё
assert ns['chosen']({'bkm_sel': {'k': ['bill', 'm/1.jpg']}}, 'k', ids) == ['bill', 'm/1.jpg']
assert ns['chosen']({'bkm_sel': {'k': []}}, 'k', ids) == [] and ns['chosen']({'bkm_sel': {'other': []}}, 'k', ids) == ids
print('OK')
