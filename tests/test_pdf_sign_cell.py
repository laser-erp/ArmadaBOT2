"""9.12: заявка №480 Метпром-Урала — наши реквизиты в ячейке таблицы, «Перевозчик:» над ней. Печать вставала на границу таблицы
(принималась за черту подписи). Теперь — в свободное место ячейки под реквизитами. Координаты — из настоящего PDF
(ДИАГ diag-zvsign): страница 595×842, «Перевозчик:» (84, 612, 136, 625), «Заказчик:» (333…), картинка заказчика (303, 625, 561, 820).
Запуск: python tests/test_pdf_sign_cell.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import pymupdf as fitz
from PIL import Image

from utils import pdf_sign

d = tempfile.mkdtemp()
for name, color in (('sign.png', (0, 0, 200)), ('stamp.png', (0, 0, 120))):
    Image.new('RGBA', (200, 200), color + (255,)).save(os.path.join(d, name))
pdf_sign._imgs = lambda: (os.path.join(d, 'sign.png'), os.path.join(d, 'stamp.png'))


def make():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((84, 622), 'Перевозчик:', fontsize=9, fontname='dv', fontfile='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    page.insert_text((333, 622), 'Заказчик:', fontsize=9, fontname='dv', fontfile='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    page.insert_text((50, 60), '12. В случае предоставления ТРН оплата не производится.', fontsize=9, fontname='dv', fontfile='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    for i, t in enumerate(['ООО АРМАДА', '196006, г. Санкт-Петербург', 'ИНН/КПП:7802655283/781001001', 'Расчётный: 40702810420000043837',
                           'БИК: 044525104', 'Корр. счет: 30101810745374525104']):
        page.insert_text((50, 650 + i * 13), t, fontsize=9, fontname='dv', fontfile='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    page.draw_rect(fitz.Rect(45, 626, 300, 822), color=(0, 0, 0), width=0.8)  # таблица: верх, низ, лево, середина
    page.draw_line((300, 626), (300, 822), width=0.8)
    page.draw_line((300, 626), (560, 626), width=0.8)
    page.draw_rect(fitz.Rect(303, 628, 560, 820), color=(0.5, 0.5, 0.5), width=0.5)  # картинка заказчика
    return doc.tobytes()


out, why = pdf_sign.sign_pdf(make())
assert out and not why, why
page = fitz.open(stream=out, filetype='pdf')[0]
# картинки, добавленные нами (кроме нашей нарисованной «картинки заказчика» — её здесь нет)
rects = [fitz.Rect(i['bbox']) for i in page.get_image_info()]
assert len(rects) == 2, rects
text_bottom = max(w[3] for w in page.get_text('words') if 45 < w[0] < 297 and 640 < w[1] < 800 and 'Подписано' not in w[4]
                  and not w[4].startswith(('Штраф', 'налож', 'возмещает')))
for r in rects:
    assert r.x0 >= 45 and r.x1 <= 300, ('вышло за ячейку по ширине', r)
    assert r.y0 >= 626 and r.y1 <= 822, ('вышло за ячейку по высоте', r)
    assert r.y0 >= 700, ('на границе/заголовке, а не под реквизитами', r)
note = [w for w in page.get_text('words') if w[4].startswith('Подписано')]
assert note and note[0][1] > 800, ('оговорка не внизу листа', note)  # 9.12 (Евгений): оговорку оставить внизу
print('OK')
