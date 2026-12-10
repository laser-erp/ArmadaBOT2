"""Текст из заявки любого вида (Евгений 24.11: «во всех возможных»): PDF, скан, фото, скриншот, Word (.docx/.doc), Excel (.xlsx/.xls), RTF, текст.

Шаг 1 распознавания заявок: только достаём текст. Поля (дата, маршрут, ставка…) — следующий шаг, по образцам заявок.
Всё бесплатно и на сервере: PyMuPDF (PDF), python-docx (Word), openpyxl/xlrd (Excel), antiword (.doc), striprtf (RTF), Tesseract (фото и сканы, рус+англ).
Библиотеки подгружаются только при вызове — бот запускается и без них.
"""
import os

OCR_LANG = 'rus+eng'
MIN_TEXT = 40  # меньше символов на странице PDF — считаем, что это скан, и распознаём картинку
IMAGES = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff', '.gif'}
TEXTS = {'.txt', '.csv', '.md'}


class NotSupported(Exception):
    """Формат, который бот не читает (архивы, HEIC и т. п.) — просим пересохранить или прислать фото."""


def _ocr_image(img):
    """psm 4 — читать построчно слева направо: в таблицах заявок подпись и значение остаются в одной строке
    (по умолчанию Tesseract читал таблицу столбцами — сначала все подписи, потом все значения)."""
    import pytesseract
    return pytesseract.image_to_string(img, lang=OCR_LANG, config='--psm 4')


def _pdf(path, sort=False):
    """sort — текст по месту на странице (25.11: у Лунева телефон «контакты» вписан поверх бланка и без сортировки
    уходил в конец текста)."""
    import pymupdf as fitz
    parts, scanned = [], 0
    with fitz.open(path) as doc:
        for page in doc:
            text = page.get_text(sort=sort)
            if len(text.strip()) < MIN_TEXT:
                from PIL import Image
                pix = page.get_pixmap(dpi=300)
                text = _ocr_image(Image.frombytes('RGB', (pix.width, pix.height), pix.samples))
                scanned += 1
            parts.append(text)
    return '\n'.join(parts), ('скан PDF' if scanned else 'PDF')


def _docx(path):
    import docx
    d = docx.Document(path)
    lines = [p.text for p in d.paragraphs]
    for table in d.tables:
        for row in table.rows:
            cells = []
            for c in row.cells:  # объединённые ячейки повторяются — берём один раз
                if c.text not in cells:
                    cells.append(c.text)
            lines.append(' | '.join(cells))
    return '\n'.join(lines), 'Word'


def _xlsx(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    lines = []
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            vals = [str(v) for v in row if v not in (None, '')]
            if vals:
                lines.append(' | '.join(vals))
    return '\n'.join(lines), 'Excel'


def _xls(path):
    import xlrd
    lines = []
    for ws in xlrd.open_workbook(path).sheets():
        for r in range(ws.nrows):
            vals = [str(v) for v in ws.row_values(r) if v not in (None, '')]
            if vals:
                lines.append(' | '.join(vals))
    return '\n'.join(lines), 'Excel (старый)'


def _doc(path):
    import subprocess
    try:
        out = subprocess.run(['antiword', '-w', '0', path], capture_output=True, timeout=60)
    except FileNotFoundError:
        raise NotSupported('.doc (на сервере нет antiword)')
    if out.returncode:
        raise NotSupported('.doc (файл не читается — пересохраните в .docx или пришлите фото)')
    return out.stdout.decode('utf-8', 'replace'), 'Word (старый)'


def _rtf(path):
    from striprtf.striprtf import rtf_to_text
    with open(path, encoding='utf-8', errors='replace') as f:
        return rtf_to_text(f.read()), 'RTF'


def _image(path, scale=1.6):
    """scale — во сколько раз увеличить (скриншот ~900 px читается с ошибками: «Далуг» вместо «Дадут»).
    Результат зависит от масштаба (24.11: при 1,6 и 2,0 всё верно, при 1,9 — нет) — utils/zayavka_read.py
    при нехватке полей перечитывает в другом масштабе."""
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(Image.open(path)).convert('L')  # фото с телефона бывает повёрнуто
    k = scale * min(1.0, 1000 / img.width)  # масштаб считаем от ширины ~1000 px (крупное фото не раздуваем)
    if abs(k - 1) > 0.05:
        img = img.resize((int(img.width * k), int(img.height * k)), Image.LANCZOS)
    text = _ocr_image(img)
    if _numbers(text) < 3:  # 1.12: фото экрана (рябь) — карточка «Ратибора»: ИНН/КПП/счета не видны;
        sharp = ImageOps.autocontrast(img, cutoff=2).point(lambda p: 255 if p > 150 else 0)  # чёрно-белое — видны все
        again = _ocr_image(sharp)
        if _numbers(again) > _numbers(text):
            text = text + '\n' + again  # оба: в первом — подписи и название, во втором — номера
    if _numbers(text) < 4 or _lost(text):  # своё прочитало плохо — распознавание Яндекса (utils/yandex_ocr)
        from utils.yandex_ocr import recognize
        ya = recognize(img)
        if ya and (_numbers(ya) > _numbers(text) or (_lost(text) and not _lost(ya))):
            # 1.12 «Ратибор»: подписи КПП/БИК/р/с видны, номеров нет — Яндекс первым, своё следом (подписи/название)
            return ya + '\n' + text, 'фото (распознал Яндекс)'
    return text, 'фото/скриншот'


def _lost(text):
    """Подписи реквизитов на фото есть, а номеров к ним нет (карточка с экрана: «КПП», «БИК» прочитаны, числа — нет)."""
    import re
    t = re.sub(r'(?<=\d)[ \-](?=\d)', '', text or '')
    want = [(r'(?i)\bКПП\b', r'(?<!\d)\d{4}0[1-9]\d{3}(?!\d)'), (r'(?i)\bБИК\b', r'(?<!\d)04\d{7}(?!\d)'),
            (r'(?i)расч\w*\s+сч|р\s*/\s*с', r'(?<!\d)40[5-8]\d{17}(?!\d)')]
    return any(re.search(label, t) and not re.search(num, t) for label, num in want)


def _numbers(text):
    """Сколько длинных номеров (ИНН, КПП, счета, телефоны) удалось прочитать — мера качества распознавания."""
    import re
    return len(re.findall(r'\d{9,}', re.sub(r'[ \-]', '', text or '')))


def extract(path, scale=1.6, sort=False):
    """(текст, откуда) из файла заявки. NotSupported — формат не читаем. scale — только для фото, sort — для PDF."""
    ext = os.path.splitext(path)[1].lower()
    if ext == '.pdf':
        text, how = _pdf(path, sort)
    elif ext == '.docx':
        text, how = _docx(path)
    elif ext in ('.xlsx', '.xlsm'):
        text, how = _xlsx(path)
    elif ext == '.xls':
        text, how = _xls(path)
    elif ext == '.doc':
        text, how = _doc(path)
    elif ext == '.rtf':
        text, how = _rtf(path)
    elif ext in IMAGES:
        text, how = _image(path, scale)
    elif ext in TEXTS:
        with open(path, encoding='utf-8', errors='replace') as f:
            text, how = f.read(), 'текст'
    else:
        raise NotSupported(ext or 'без расширения')
    return clean(text), how


def clean(text):
    """Убираем пустые строки и лишние пробелы — так проще искать поля."""
    lines = (' '.join(line.split()) for line in (text or '').splitlines())
    return '\n'.join(line for line in lines if line)
