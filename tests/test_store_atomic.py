"""16.12 (аудит 3.5): запись JSON атомарная (уникальный tmp → os.replace) и под локом: bank_store.save,
zayavka_store.save (чтение-изменение-запись), trip_status. Параллельные записи не бьют файл и не теряют поля.
Запуск: python tests/test_store_atomic.py"""
import os
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import bank_store, zayavka_store as zs, trip_status as ts  # noqa: E402

bank_store.BASE = tempfile.mkdtemp()
zs.BASE = tempfile.mkdtemp()
ts.FILE = os.path.join(tempfile.mkdtemp(), 'trip_status.json')
ts._status = {}
N = 24
errs = []


def run_threads(fn, n=N):
    th = [threading.Thread(target=fn, args=(i,)) for i in range(n)]
    for t in th:
        t.start()
    for t in th:
        t.join()


def tmp_left(d):
    return [x for x in os.listdir(d) if x.endswith('.tmp')]


# 1. bank_store.save: параллельная запись + читатель никогда не видит битый JSON
bank_store.save('race', {'who': -1, 'data': list(range(50))})
stop = threading.Event()
bad = []


def reader():
    while not stop.is_set():
        d = bank_store.load('race')
        if not isinstance(d, dict) or 'who' not in d or (d['who'] != -1 and len(d.get('data') or []) != 50):
            bad.append(d)
            return


rt = threading.Thread(target=reader)
rt.start()


def save_race(i):
    try:
        for _ in range(15):
            bank_store.save('race', {'who': i, 'data': list(range(50))})
    except Exception as e:  # noqa: BLE001
        errs.append(e)


run_threads(save_race)
stop.set()
rt.join()
assert not errs and not bad, (errs, bad)
assert bank_store.load('race')['who'] in range(N) and not tmp_left(bank_store.BASE)

# 2. save_doc: параллельные отметки разных счетов не затирают друг друга
def save_doc(i):
    try:
        bank_store.save_doc(f'k{i}', n=i, status='paid')
    except Exception as e:  # noqa: BLE001
        errs.append(e)


run_threads(save_doc)
docs = bank_store.load('docs')
assert not errs and len(docs) == N and all(docs[f'k{i}']['n'] == i for i in range(N)), (errs, len(docs))
assert not tmp_left(bank_store.BASE)

# 3. zayavka_store.save: чтение-изменение-запись под локом — ни одно поле не теряется
zid = zs.new()
zs.save(zid, seed=1)
stop2 = threading.Event()
bad2 = []


def reader2():
    while not stop2.is_set():
        m = zs.load(zid)
        if not isinstance(m, dict) or m.get('seed') != 1:
            bad2.append(m)
            return


rt2 = threading.Thread(target=reader2)
rt2.start()


def save_meta(i):
    try:
        zs.save(zid, **{f'k{i}': i})
    except Exception as e:  # noqa: BLE001
        errs.append(e)


run_threads(save_meta)
stop2.set()
rt2.join()
meta = zs.load(zid)
assert not errs and not bad2, (errs, bad2)
assert meta.get('seed') == 1 and all(meta.get(f'k{i}') == i for i in range(N)), (meta, errs)
assert not tmp_left(os.path.join(zs.BASE, zid))

# 4. trip_status: параллельные статусы разных водителей сохраняются все, файл цел
ts.set_loaded(-1)


def set_status(i):
    try:
        (ts.set_loaded if i % 2 else ts.set_loading)(i)
        ts.set_unload(i)
    except Exception as e:  # noqa: BLE001
        errs.append(e)


run_threads(set_status)
loaded = ts._load()
assert not errs and loaded.get(-1) == 'loaded' and all(loaded.get(i) == 'unload' for i in range(N)), (loaded, errs)
assert not tmp_left(os.path.dirname(ts.FILE))
ts.reset(0)
assert 0 not in ts._load() and ts._load().get(1) == 'unload'
print('OK test_store_atomic')
