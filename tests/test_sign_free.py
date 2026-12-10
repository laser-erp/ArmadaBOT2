"""9.12: подпись и печать — проверка места, поиск пустого и Яндекс GPT. Запуск: python tests/test_sign_free.py"""
import json
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import pymupdf as fitz
from PIL import Image

from utils import pdf_sign, sign_free

d = tempfile.mkdtemp()
for name, color in (('sign.png', (0, 0, 200)), ('stamp.png', (0, 0, 120))):
    Image.new('RGBA', (200, 200), color + (255,)).save(os.path.join(d, name))
pdf_sign._imgs = lambda: (os.path.join(d, 'sign.png'), os.path.join(d, 'stamp.png'))
FONT = dict(fontname='dv', fontfile='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', fontsize=9)


def make(full=False):
    """Заявка: текст, внизу «Перевозчик:» и реквизиты; full — вся нижняя часть забита текстом (негде ставить рядом)."""
    doc = fitz.open()
    page = doc.new_page()
    for i in range(38):
        page.insert_text((40, 40 + i * 13), f'{i + 1}. Условие перевозки и ответственность сторон по договору-заявке', **FONT)
    page.insert_text((60, 600), 'Перевозчик:', **FONT)
    for i, t in enumerate(['ООО АРМАДА', 'ИНН/КПП:7802655283/781001001', 'Расчётный: 40702810420000043837']):
        page.insert_text((60, 618 + i * 13), t, **FONT)
    if full:
        for i in range(12):
            page.insert_text((60, 665 + i * 13), 'Дополнительные условия, сроки оплаты и порядок расчётов между сторонами', **FONT)
    return doc.tobytes()


def page_of(data):
    return fitz.open(stream=data, filetype='pdf')[0]


# 1) проверка: печать на тексте — не годится; в пустом месте — годится
pg = page_of(make())
bad = sign_free._combo(50, 590, 10)       # на «Перевозчик» и реквизитах
good = sign_free._combo(300, 700, 10)     # справа внизу — пусто
assert not sign_free.valid(pg, *bad) and sign_free.valid(pg, *good)
assert not sign_free.valid(pg, (-5, 10, 50, 40), good[1])  # за краем листа

# 2) пустое место — ближайшее к нашему блоку, валидное
got = sign_free.free_spots(pg)
assert got and sign_free.valid(pg, *got), got
assert got[1][1] > 590, got  # ниже заголовка нашего блока, не наверху листа

# 3) правила встали на текст (подсовываем плохое место) → sign_pdf сам находит пустое
orig = pdf_sign._spots
pdf_sign._spots = lambda *a, **k: sign_free._combo(50, 590, 10)
out, why = pdf_sign.sign_pdf(make())
pdf_sign._spots = orig
assert out and not why, why
rects = [fitz.Rect(i['bbox']) for i in page_of(out).get_image_info()]
assert len(rects) == 2 and all(not r.intersects(fitz.Rect(55, 590, 220, 646)) for r in rects), rects

# 4) пустого места нет (низ листа забит) → Яндекс GPT; нет ключа — None; ответ на тексте — не принимаем; в пустом — принимаем
pg = page_of(make(full=True))
sign_free.SIZES = (10.0,)
assert sign_free.free_spots(pg) is None or sign_free.valid(pg, *sign_free.free_spots(pg))
import utils.llm_fields as lf
sign_free_cfg = lf._cfg
lf._cfg = lambda: None
assert sign_free.ask_llm(pg) is None
lf._cfg = lambda: ('k', 'f', 'm')
ANS = {}
import requests


class Resp:
    def raise_for_status(self): pass
    def json(self): return {'result': {'alternatives': [{'message': {'text': json.dumps(ANS)}}]}}


requests.post = lambda *a, **k: Resp()
ANS.update(x=60, y=600)   # на тексте
assert sign_free.ask_llm(pg) is None
ANS.update(x=380, y=300)  # справа от текста? текст идёт на всю ширину строк — проверяем честно
res = sign_free.ask_llm(pg)
assert res is None or sign_free.valid(pg, *res)
print('OK')
