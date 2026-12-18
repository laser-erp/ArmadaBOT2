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


def scan_spots(words, height, width=None):
    """Место подписи на скане: нижний блок «Подписи сторон» и черта справа от фамилии.
    В AS-NOVA это 2-я страница: «______ Наволоцкий Е.Н.». Берём правую нижнюю черту.
    → (подпись, печать) или None."""
    import re
    from utils.pdf_sign import _on_line
    low = [w for w in words if w[1] > height * 0.70]
    if not low:
        return None
    if not any('подпис' in w[4].lower() for w in low):
        return None
    lines = [w for w in words if re.search(r'_{3,}', w[4]) and w[1] > height * 0.70]
    if not lines:
        return None
    line = max(lines, key=lambda w: (w[0], w[1]))
    line_w = line[2] - line[0]
    if line_w < 30:
        return None
    # Подпись+печать занимают по ширине ≈15,6h, по высоте снизу ≈5,1h от черты.
    # h=5.5 на А4 даёт подпись справа от «Наволоцкий» и не вылезает за нижний край.
    h = min(6.0, line_w / 15.6, (height - 3 - line[3]) / 5.1)
    if h < 3.5:
        return None
    cx = (line[0] + line[2]) / 2
    sign, _ = _on_line(cx, line[3], h)
    # Настоящая круглая печать — 40 мм; у заказчика на скане примерно такой же размер.
    d = 40 * 72 / 25.4
    sx = max(4 + d / 2, min((width or 612) - 4 - d / 2, cx - 6))
    sy = max(4 + d / 2, min(height - 4 - d / 2, line[3] - 30))
    return sign, (sx - d / 2, sy - d / 2, sx + d / 2, sy + d / 2)
