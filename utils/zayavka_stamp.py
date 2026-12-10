"""Реквизиты заказчика, которых нет в тексте PDF (9.12, заявка №480 Метпром-Урала: колонка «Заказчик» внизу — картинка
со штампом, в тексте PDF только «Перевозчик: Заказчик:» и наши реквизиты → бот писал «Заказчик: —», ИНН не нашёл).
Страницу рисуем и читаем нижнюю часть: свои правила (Tesseract), нет ИНН — Яндекс (utils/yandex_ocr)."""
import re

from utils.zayavka_fields import OUR_INN

FORM = r'(?:ООО|OOO|ОАО|АО|ЗАО|ПАО|ИП)'
OUR = re.compile(r'арм[аa]да', re.I)


def pick(text):
    """(название, ИНН) заказчика из распознанного текста нижней части страницы; чего нет — пустая строка."""
    inns = [i for i in re.findall(r'ИНН\D{0,8}(\d{10}|\d{12})(?!\d)', text or '') if i != OUR_INN]
    inn = inns[0] if inns else ''
    lines = [re.sub(r'\s+', ' ', l).strip() for l in (text or '').splitlines()]
    name = ''
    stop = rf'(?=\s+{FORM}\b|\s+(?:юр|почт|факт|адрес)|\s+\d{{6}}|$)'  # две колонки в одной строке: «ООО АРМАДА ООО ПКФ «Метпром-Урал»»
    for l in lines:
        for m in re.finditer(rf'\b{FORM}\s*[«"“]?[^,;|]{{2,60}}?{stop}', l, re.I):
            if not OUR.search(m.group(0)):
                name = m.group(0).strip(' ,.')
                break
        if name:
            break
    name = re.sub(r'\b[O0]{3}\b', 'ООО', name)
    if name.count('«') > name.count('»'):
        name += '»'
    return name, inn


def _pages(path):
    import pymupdf as fitz
    from PIL import Image
    with fitz.open(path) as doc:
        for page in doc:
            pix = page.get_pixmap(dpi=300)
            img = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
            low = img.crop((0, int(img.height * 0.45), img.width, img.height))  # реквизиты — внизу страницы
            w = low.width
            # две колонки («Перевозчик | Заказчик») читаем по отдельности — строки не перемешиваются
            yield low.crop((int(w * 0.46), 0, w, low.height)), low.crop((0, 0, int(w * 0.54), low.height))


def from_pdf(path):
    """(название, ИНН, распознанный текст блока заказчика) — с картинки страницы. Ничего не нашли — ('', '', '').
    Текст блока (адреса, КПП, ОГРН) потом разбирают те же правила, что и карточки: utils/requisites."""
    from utils.zayavka_text import _ocr_image
    best = ('', '', '')
    for halves in _pages(path):
        for img in halves:
            text = _ocr_image(img)
            name, inn = pick(text)
            if not inn:  # штамп поверх текста — Tesseract номера не видит; Яндекс читает лучше
                from utils.yandex_ocr import recognize
                ya = recognize(img)
                n2, i2 = pick(ya)
                if i2:
                    text, name, inn = ya, name or n2, i2
            if inn:
                return name, inn, text
            if not best[2] and name:
                best = (name, '', text)
    return best
