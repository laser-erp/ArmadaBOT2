"""ВУ/СНИЛС/фото водителя из Армады (28.12.2026): маппинг, кэш, fallback на старые файлы, запись PATCH.
Без сети: armada_sync._call подменён. Запуск: python tests/test_armada_driver_pull.py"""
import base64
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], GS_macros='', GS_table='')
sys.modules['config'] = cfg
from utils import (armada_driver_pull as P, armada_driver_write as W,  # noqa: E402
                   armada_sync, bank_store, pack_armada, pack_store)

TMP = tempfile.mkdtemp()
bank_store.BASE = os.path.join(TMP, 'bank')
pack_store.DIR = os.path.join(TMP, 'pack')
W.CACHE_DIR = os.path.join(TMP, 'cache')
os.makedirs(pack_store.DIR, exist_ok=True)
bank_store.save('armada_sync', {'enabled': True, 'url': 'http://x', 'login': 'l', 'pin': 'p', 'spaceId': 'sp1'})

FRONT = 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xff\xe0front').decode()
BACK = 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xff\xe0back').decode()
DRIVER = {'id': 'd1', 'spaceId': 'sp1', 'companyId': 'c1', 'name': 'Наволоцкий Е.Н.',
          'phone': '+7 965 073-00-02', 'licenseNo': '51 27 115630', 'licenseIssuedAt': '27.08.2016',
          'snils': '123-456-789 00', 'licensePhotoFront': FRONT, 'licensePhotoBack': BACK,
          'passportPhoto': FRONT, 'passportRegPhoto': BACK}
CALLS, PATCHES, MODE = [], [], {'read': 'ok', 'write': 'ok'}


def fake_call(method, path, body=None):
    CALLS.append((method, path))
    if method == 'GET' and path == '/admin/super/spaces/sp1/state':
        if MODE['read'] == 'error':
            raise RuntimeError('boom')
        return {'payload': {'drivers': [DRIVER] if MODE['read'] == 'ok' else []}}
    if method == 'PATCH' and path.startswith('/drivers/'):
        PATCHES.append(body['driver'])
        if MODE['write'] == 'error':
            raise RuntimeError('boom')
        return {'rev': 5}
    raise AssertionError((method, path))


armada_sync._call = fake_call

# 1. Чтение: поля карточки Армады → ВУ/СНИЛС/фото, матч по имени/телефону/id, кэш
d = P.driver_docs(name='Наволоцкий Е.Н.')
assert d['vu'] == '51 27 115630 от 27.08.2016', d
assert d['licenseNo'] == '51 27 115630' and d['issuedAt'] == '27.08.2016'
assert d['snils'] == '123-456-789 00' and d['source'] == 'armada'
assert d['from']['vu'] == 'armada' and d['from']['snils'] == 'armada'
assert d['photos']['licensePhotoFront'] == FRONT and d['photos']['licensePhotoBack'] == BACK
assert d['driverId'] == 'd1'
assert P.driver_docs(phone='+79650730002')['driverId'] == 'd1'
assert P.driver_docs(driver_id='d1')['vu'].startswith('51 27')
assert P.driver_docs(name='Другой Водитель')['source'] == 'none'
assert len([c for c in CALLS if c[0] == 'GET']) == 1, CALLS  # кэш 45 с

# 2. Армада пуста → старые файлы бота (fallback), источник помечен bot
bank_store.save('driver_docs', {'Наволоцкий Е.Н.': {'vu': '78 12 345678 от 01.02.2020',
                                                    'snils': '999-888-777 00', 'passport': '/old.jpg'}})
MODE['read'] = 'empty'
P.invalidate()
d = P.driver_docs(name='Наволоцкий Е.Н.')
assert d['vu'] == '78 12 345678 от 01.02.2020' and d['from']['vu'] == 'bot', d
assert d['snils'] == '999-888-777 00' and d['from']['snils'] == 'bot' and d['source'] == 'bot'
assert d['photos'] == {}

# 3. Частично в Армаде, остальное — из файла бота; пустое поле Армады не затирает
DRIVER['snils'] = ''
MODE['read'] = 'ok'
P.invalidate()
d = P.driver_docs(name='Наволоцкий Е.Н.')
assert d['from']['vu'] == 'armada' and d['from']['snils'] == 'bot' and d['snils'] == '999-888-777 00'
DRIVER['snils'] = '123-456-789 00'

# 4. Ошибка API → fallback и 60 с не дёргаем Армаду
MODE['read'] = 'error'
P.invalidate()
CALLS.clear()
d = P.driver_docs(name='Наволоцкий Е.Н.')
assert d['source'] == 'bot' and d['vu'].startswith('78 12')
n = len(CALLS)
P.driver_docs(name='Наволоцкий Е.Н.')
assert len(CALLS) == n, CALLS
MODE['read'] = 'ok'
P.invalidate()

# 5. Разбор строки ВУ и запись только переданных полей в карточку (PATCH /drivers/:id)
assert P.split_vu('78 12 345678 от 01.02.2020') == ('78 12 345678', '01.02.2020')
assert P.split_vu('78 12 345678 01.02.2020') == ('78 12 345678', '01.02.2020')
assert P.split_vu('78 12 345678') == ('78 12 345678', '')
PATCHES.clear()
r = W.save(name='Наволоцкий Е.Н.', snils='111-222-333 44')
assert r['ok'] and PATCHES[-1] == {'id': 'd1', 'spaceId': 'sp1', 'companyId': 'c1',
                                   'snils': '111-222-333 44'}, PATCHES[-1]
n = len(PATCHES)
assert W.save(name='Наволоцкий Е.Н.', snils='')['ok'] is False and len(PATCHES) == n
MODE['write'] = 'error'
r = W.save(name='Наволоцкий Е.Н.', snils='x')
assert r['ok'] is False and r['why'] == 'armada_error'
MODE['write'] = 'ok'

# 6. Фото из state.drivers (data-URL) декодируется без PB; файл → data-URL для PATCH
p = W.photo_file(FRONT, 'd1_licensePhotoFront')
assert p and p.startswith(W.CACHE_DIR) and open(p, 'rb').read() == b'\xff\xd8\xff\xe0front', p
jpg = os.path.join(TMP, 'x.jpg')
open(jpg, 'wb').write(b'jpgdata')
assert W.file_data_url(jpg) == 'data:image/jpeg;base64,' + base64.b64encode(b'jpgdata').decode()
assert W.file_data_url(os.path.join(TMP, 'x.pdf')) == ''

# 7. «Пакет»: ВУ и паспорт из Армады, старые файлы — fallback, файлы не удаляются
old_front = pack_store.add('Водительское удостоверение', '.jpg')
open(old_front, 'wb').write(b'old-front')
old_back = pack_store.add('Водительское удостоверение', '.jpg')
open(old_back, 'wb').write(b'old-back')
P.invalidate()
files = pack_store.letter(driver='Наволоцкий Е.Н.')[4]
vu = [(n, p) for n, p in files if 'Водительское удостоверение' in n]
assert len(vu) == 2 and all(p.startswith(W.CACHE_DIR) for _, p in vu), vu
assert os.path.exists(old_front) and os.path.exists(old_back)  # старые файлы бота не тронуты
assert pack_armada.driver_files('Наволоцкий Е.Н.')[0][1].startswith(W.CACHE_DIR)
MODE['read'] = 'empty'
P.invalidate()
files = pack_store.letter(driver='Наволоцкий Е.Н.')[4]
vu = [(n, p) for n, p in files if 'Водительское удостоверение' in n]
assert sorted(p for _, p in vu) == sorted([old_front, old_back]), vu
pack_store.clear()
MODE['read'] = 'ok'
P.invalidate()
assert pack_armada.counts().get('Водительское удостоверение') == 2

# 8. Путевой лист берёт ВУ/СНИЛС из Армады (через общий docs), fallback — старый файл
MODE['read'] = 'ok'
P.invalidate()
from utils import waybill  # noqa: E402
assert waybill.docs('Наволоцкий Е.Н.')['vu'] == '51 27 115630 от 27.08.2016'
MODE['read'] = 'empty'
P.invalidate()
assert waybill.docs('Наволоцкий Е.Н.')['snils'] == '999-888-777 00'

print('ok: ВУ/СНИЛС/фото водителя из Армады, fallback на файлы бота, запись PATCH')
