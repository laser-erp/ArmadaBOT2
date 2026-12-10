"""Текст из заявки любого вида: делаем одну заявку в каждом формате и проверяем, что бот её прочитал.
Нужно: pip install pymupdf python-docx openpyxl xlrd xlwt striprtf pytesseract pillow; apt: tesseract-ocr tesseract-ocr-rus.
Запуск: python tests/test_zayavka_text.py"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from utils.zayavka_text import extract, NotSupported

FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
LINES = ['ЗАЯВКА № 125 на перевозку груза', 'Дата погрузки: 26.11.2026', 'Погрузка: Санкт-Петербург, ул. Салова 27',
         'Выгрузка: Москва, Каширское ш. 1', 'Ставка: 45 000 руб. с НДС']
MUST = ['заявка', '26.11.2026', 'салова', 'москва', '45']
D = tempfile.mkdtemp()


def p(name):
    return os.path.join(D, name)


def picture(path, size=28):
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new('RGB', (1400, 60 + 60 * len(LINES)), 'white')
    dr, f = ImageDraw.Draw(img), ImageFont.truetype(FONT, size)
    for i, line in enumerate(LINES):
        dr.text((40, 30 + 60 * i), line, fill='black', font=f)
    img.save(path)
    return path


def make():
    import pymupdf as fitz, docx, openpyxl, xlwt
    files = {}
    doc = fitz.open(); page = doc.new_page()
    page.insert_font(fontname='dv', fontfile=FONT)
    for i, line in enumerate(LINES):
        page.insert_text((50, 80 + 25 * i), line, fontname='dv', fontsize=12)
    doc.save(p('text.pdf')); files['PDF'] = p('text.pdf')
    scan = fitz.open(); pg = scan.new_page(width=1400, height=400); pg.insert_image(pg.rect, filename=picture(p('s.png')))
    scan.save(p('scan.pdf')); files['скан PDF'] = p('scan.pdf')
    files['фото'] = picture(p('photo.jpg'))
    files['скриншот'] = picture(p('small.png'), size=14)
    d = docx.Document(); d.add_paragraph(LINES[0]); t = d.add_table(rows=4, cols=2)
    for i, line in enumerate(LINES[1:]):
        k, v = line.split(': ', 1); t.cell(i, 0).text, t.cell(i, 1).text = k, v
    d.save(p('z.docx')); files['Word'] = p('z.docx')
    wb = openpyxl.Workbook(); ws = wb.active
    for line in LINES: ws.append(line.split(': ', 1))
    wb.save(p('z.xlsx')); files['Excel'] = p('z.xlsx')
    wb = xlwt.Workbook(); ws = wb.add_sheet('1')
    for i, line in enumerate(LINES): ws.write(i, 0, line)
    wb.save(p('z.xls')); files['Excel старый'] = p('z.xls')
    rtf = '{\\rtf1\\ansi ' + '\\par '.join(''.join(f'\\u{ord(c)}?' if ord(c) > 127 else c for c in l) for l in LINES) + '}'
    open(p('z.rtf'), 'w').write(rtf); files['RTF'] = p('z.rtf')
    open(p('z.txt'), 'w', encoding='utf-8').write('\n'.join(LINES)); files['текст'] = p('z.txt')
    return files


def main():
    bad = 0
    for kind, path in make().items():
        text, how = extract(path)
        low = text.lower()
        miss = [m for m in MUST if m not in low]
        print(f'{"✅" if not miss else "❌"} {kind:13} ({how}): {len(text)} симв.' + (f' — не нашёл {miss}' if miss else ''))
        if miss:
            print('   ', text.replace('\n', ' / ')[:300]); bad += 1
    try:
        extract(p('z.zip')); bad += 1
    except NotSupported:
        print('✅ архив — «не читаю», без падения')
    print('OK' if not bad else f'ОШИБОК: {bad}')
    sys.exit(1 if bad else 0)


main()
