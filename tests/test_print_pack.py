"""1.12: 🖨 печать пакетом — счёт, акт, конверт одним PDF (Ф103 — по кнопке); чего нет — сказать. Без сети.
Запуск: python tests/test_print_pack.py"""
import os
import sys
import tempfile
import types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import pymupdf  # noqa: E402
import importlib.util  # noqa: E402
from utils import bank_store, tochka, pdf_brand, pochta_otpravka as po  # noqa: E402
import utils.pochta_letters as pl  # noqa: E402

spec = importlib.util.spec_from_file_location('print_pack', os.path.join(ROOT, 'handlers/admin/print_pack.py'))
pp = importlib.util.module_from_spec(spec); spec.loader.exec_module(pp)


def page(text):
    d = pymupdf.open(); d.new_page().insert_text((72, 72), text); return d.tobytes()


bank_store.BASE = tempfile.mkdtemp(); bank_store._to_sheet = lambda *a: None
bank_store.save('docs', {'t16': {'bill': 'B1', 'act': 'A1', 'track_id': '16'}})
tochka.pdf = lambda kind, code, did: page(f'{kind} {did}')
SIGNED = []
pdf_brand.apply = lambda data, kind, signed=True: SIGNED.append(signed) or data
po.PATH = os.path.join(tempfile.mkdtemp(), 'k.json'); pl.LETTERS = os.path.join(tempfile.mkdtemp(), 'l.json')
po.save(token='T'); po.save(login='l'); po.save(password='p')
pl.remember('armada-16', id=2464521279, track='80204028171018', batch='1')
po._call = lambda method, path, **kw: types.SimpleNamespace(content=page('envelope' if '/forms/2464' in path else 'f103'))
from utils import zayavka_queue as zq  # noqa: E402
SZ = os.path.join(tempfile.mkdtemp(), 'src.pdf')
open(SZ, 'wb').write(page('zayavka src'))
ZMETA = {'src': SZ}
zq.for_track = lambda t: ('z1', dict(ZMETA))
pdfs, lack = pp.parts('16')
assert [t for t, _ in pdfs] == ['Счёт', 'Акт', 'Договор-заявка', 'Конверт'] and lack == [], (pdfs, lack)
assert SIGNED == [False, False]  # для печати — без подписи и печати, только логотип
merged = pymupdf.open(stream=pp.merge(pdfs), filetype='pdf')
assert merged.page_count == 4 and 'zayavka src' in merged[2].get_text() and 'envelope' in merged[3].get_text()
bank_store.save('docs', {})
pdfs, lack = pp.parts('16')
assert [t for t, _ in pdfs] == ['Договор-заявка', 'Конверт'] and any('счёт' in x for x in lack), lack
# одно письмо на два заказа — счета и акты обоих, один конверт
bank_store.save('docs', {'t16': {'bill': 'B1', 'act': 'A1'}, 't18': {'bill': 'B2', 'act': 'A2'}})
pl.remember('armada-16', tids=['16', '18'])
pdfs, lack = pp.parts('16')
assert [t for t, _ in pdfs] == ['Счёт №16', 'Акт №16', 'Счёт №18', 'Акт №18', 'Договор-заявка №16', 'Договор-заявка №18', 'Конверт'], [t for t, _ in pdfs]
# файла заявки нет — печатаем остальное и говорим, чего нет; скан-фото заявки — переводим в PDF
ZMETA.clear()
pdfs, lack = pp.parts('16')
assert not any(t.startswith('Договор') for t, _ in pdfs) and any('файла заявки нет' in x for x in lack), lack
JP = os.path.join(tempfile.mkdtemp(), 'src.jpg')
pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), False); pix.clear_with(200); open(JP, 'wb').write(pix.tobytes('jpg'))
ZMETA['src'] = JP
assert pp.print_zayavka('16')[:4] == b'%PDF'
# 8.12: печатная заявка — без подписи и печати, но с оговоркой (условия «Армады») рядом с местом подписи
from utils import pdf_sign, sign_terms  # noqa: E402
doc = pymupdf.open()
pg = doc.new_page(width=595, height=842)
FF = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
kw = dict(fontfile=FF, fontname='f1') if os.path.exists(FF) else {}
pg.insert_text((60, 700), 'Заказчик          Перевозчик', fontsize=11, **kw)
pg.insert_text((60, 740), 'Подпись          Подпись', fontsize=11, **kw)
SRC2 = os.path.join(tempfile.mkdtemp(), 'src2.pdf')
open(SRC2, 'wb').write(doc.tobytes())
out = pdf_sign.print_copy(SRC2)
res = pymupdf.open(stream=out, filetype='pdf')
assert not res[0].get_images(), 'подписи и печати быть не должно'
if kw:
    assert 'Подписано с условием' in res[0].get_text(), res[0].get_text()  # оговорка на месте
print('OK')
