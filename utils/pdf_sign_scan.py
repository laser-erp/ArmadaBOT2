"""Подпись на сканах PDF: у скана нет текстового слоя, поэтому слова ищем OCR по картинке страницы.
Отдельный файл, чтобы не раздувать utils/pdf_sign.py. Координаты возвращаем в единицах страницы PDF."""
import io
import re


def words(page, scale=2.0):
    """Слова страницы через Tesseract с координатами в PDF-пунктах."""
    import pymupdf as fitz
    import pytesseract
    from PIL import Image
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    img = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
    d = pytesseract.image_to_data(img, lang='rus+eng', output_type=pytesseract.Output.DICT)
    out = []
    for i, t in enumerate(d['text']):
        if not t.strip():
            continue
        out.append((
            d['left'][i] / scale,
            d['top'][i] / scale,
            (d['left'][i] + d['width'][i]) / scale,
            (d['top'][i] + d['height'][i]) / scale,
            t,
        ))
    return out


def _fields(words, h, wpage):
    import re
    names = [w for w in words if re.match(r'^наволоц', w[4].strip().lower(), re.I) and w[0] > wpage * 0.45]
    contexts = [w for w in words if re.search(r'(подпис|подтвержд)', w[4], re.I)]
    d = 40 * 72 / 25.4  # печать 40 мм, как у заказчика
    sign_w, sign_h = d * 0.85, d * 0.45
    out = []
    for n in names:
        if not any(abs(n[1] - c[1]) < 100 for c in contexts):
            continue
        line_y = n[3] + 3
        cx = n[0] - 55
        sx = max(4 + d / 2, min(wpage - 4 - d / 2, cx))
        sy = max(4 + d / 2, min(h - 4 - d / 2, line_y - 30))
        stamp = (sx - d / 2, sy - d / 2, sx + d / 2, sy + d / 2)
        sign = (cx - sign_w / 2, line_y - 10 - sign_h / 2, cx + sign_w / 2, line_y - 10 + sign_h / 2)
        out.append((sign, stamp))
    return out


def scan_fields(words, page):
    """Все поля, где подписывается наша сторона: «Наволоцкий» рядом с «Подписи» / «подтверждаю»."""
    return _fields(words, page.rect.height, page.rect.width)


def scan_spots(words, height, width=None):
    """Совместимость для старых тестов: первое поле."""
    got = _fields(words, height, width or 612)
    return got[0] if got else None


def sign_fields(page, fields, marks, sign, stamp, text_words):
    """Подпись+печать во всех полях скана; оговорка — в каждом поле (текст мелкий, места хватает)."""
    import pymupdf as fitz
    from utils.sign_terms import put_note
    note_words = tuple(fitz.Rect(w[0], w[1], w[2], w[3]) for w in text_words)
    # Оговорка — одна на страницу, у нижнего поля (у AS-NOVA на 2-й странице два поля).
    note_i = max(range(len(fields)), key=lambda i: fields[i][0][3]) if fields else -1
    for i, (sign_box, stamp_box) in enumerate(fields):
        if marks and stamp:
            page.insert_image(fitz.Rect(*stamp_box), filename=stamp, overlay=True)
        if marks and sign:
            page.insert_image(fitz.Rect(*sign_box), filename=sign, overlay=True)
        if i == note_i:
            try:
                put_note(page, sign_box, (stamp_box,) + note_words)
            except Exception:
                pass
