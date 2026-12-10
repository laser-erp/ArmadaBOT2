"""9.12: заявка №480 Метпром-Урала — колонка «Заказчик» внизу PDF картинкой. Запуск: python tests/test_zayavka_stamp.py"""
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from utils.zayavka_stamp import pick

# распознанный нижний блок: слева мы, справа заказчик
TXT = '''Перевозчик: Заказчик:
ООО АРМАДА ООО ПКФ «Метпром-Урал»
196006, г. Санкт-Петербург, Юридический адрес 623700, Свердловская область, МО
ИНН/КПП:7802655283/781001001 Березовский, г. Березовский, тер. Южная промзона
ИНН 6673218065
КПП 667801001
ОГРН 1106673007693'''
assert pick(TXT) == ('ООО ПКФ «Метпром-Урал»', '6673218065'), pick(TXT)
assert pick('ООО АРМАДА\nИНН 7802655283') == ('', '')
assert pick('OOO «Ромашка»\nИНН 7801234567') == ('ООО «Ромашка»', '7801234567')

LEFT = ['Перевозчик:', 'ООО АРМАДА', '196006, г. Санкт-Петербург,', 'ул. Цветочная, д.6, Литера Ж',
        'ИНН/КПП:7802655283/781001001', 'Расчётный: 40702810420000043837', 'БИК: 044525104']
RIGHT = ['Заказчик:', 'ООО ПКФ «Метпром-Урал»', 'Юридический адрес 623700, Свердловская область,', 'МО Березовский, г. Березовский,',
         'тер. Южная промзона, зд.14, к. 1', 'Почтовый адрес 623700, Свердловская область,', 'МО Березовский, г. Березовский, тер. Южная промзона',
         'ИНН 6673218065', 'КПП 667801001', 'ОГРН 1106673007693']


def pdf():
    """PDF: сверху текст заявки, внизу — две колонки картинкой (слева мы, справа заказчик), как у Метпром-Урала."""
    import pymupdf as fitz
    from PIL import Image, ImageDraw, ImageFont
    f = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 22)
    img = Image.new('RGB', (1800, 520), 'white')
    d = ImageDraw.Draw(img)
    for i, l in enumerate(LEFT):
        d.text((20, 15 + i * 44), l, fill='black', font=f)
    for i, l in enumerate(RIGHT):
        d.text((960, 15 + i * 44), l, fill='black', font=f)
    p = os.path.join(tempfile.mkdtemp(), 'zv.pdf')
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((40, 60), 'ДОГОВОР - ЗАЯВКА №480 от 09 декабря 2026 г.\nСтоимость перевозки 8000 руб.\n'
                               'Перевозчик: Заказчик:', fontname='helv', fontsize=11)
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    page.insert_image(fitz.Rect(30, 440, 565, 650), stream=buf.getvalue())
    doc.save(p)
    return p


try:
    import pytesseract  # noqa: F401
    HAVE = True
except Exception:
    HAVE = False
if HAVE:
    from utils.zayavka_stamp import from_pdf
    name, inn, text = from_pdf(pdf())
    assert inn == '6673218065' and 'Метпром' in name, (name, inn)
    assert 'АРМАДА' not in text.upper() and '7802655283' not in text, text  # колонка перевозчика не попала
    from utils.zayavka_read import _read
    t, how, f = _read(pdf())
    assert f['inn'] == '6673218065' and 'Метпром' in f['customer'], f  # весь путь чтения заявки
    from utils import requisites
    req = requisites.parse(t, f['inn'])
    assert req.get('kpp') == '667801001' and '623700' in req.get('legalAddress', ''), req
    assert '623700' in requisites.contacts(t).get('post_address', ''), requisites.contacts(t)
print('OK')
