"""✍️ Подпись и печать «Армады» на заявке заказчика (Евгений 30.11: «Теперь делаем подпись и печать на заявке»).
Ищем наш блок внизу документа: «Перевозчик» / «Исполнитель» / «Подрядчик» (последний на странице, в нижней части),
рядом — «Подпись» и «М.П.»: подпись — справа от «Подпись» под нашим словом, печать — на «М.П.» (нет — рядом).
PDF — по тексту документа; фото — по распознанным словам (tesseract). Картинки — files/brand/{sign,stamp}.png."""
import io
import os
import re

OURS = r'^(перевозчик|исполнитель|подрядчик)\W*$'


def _imgs():
    from utils.pdf_brand import DIR
    sign, stamp = os.path.join(DIR, 'sign.png'), os.path.join(DIR, 'stamp.png')
    return (sign if os.path.exists(sign) else None), (stamp if os.path.exists(stamp) else None)


def _from_line(words, height):
    """30.11 (заявка ГЕОТЕХНОЛОГИЯ: подпись встала у заголовка «Исполнитель» в реквизитах, поверх «АРМАДА»):
    строка «От исполнителя:» → «________ / ФИО /» под ней — подпись на черте. → (рамка подписи, h) или None."""
    for i, w in enumerate(words):
        if w[4].strip().lower() != 'от' or w[1] < height * 0.55:
            continue
        nxt = [v for v in words if abs(v[1] - w[1]) < 3 and 0 <= v[0] - w[2] < 15]
        if not nxt or not re.match(r'^(исполнител|перевозчик|подрядчик)', nxt[0][4].strip().lower()):
            continue
        h = max(w[3] - w[1], 8)
        line = [v for v in words if re.search(r'_{3,}', v[4]) and w[1] - h < v[1] < w[1] + 4 * h and v[0] > w[0] - 30]
        u = min(line, key=lambda v: (v[1], v[0])) if line else (w[0], w[3] + h, w[0] + 9 * h, w[3] + 2 * h, '')
        cx = (u[0] + min(u[2], u[0] + 14 * h)) / 2
        return _on_line(cx, u[3], h)
    return None


def _on_line(cx, line_y, h):
    """1.12 (Евгений: «у „Ракеты“ на полоске, а у нас нет»): подпись серединой на черте, печать — по центру черты,
    с заходом на подпись (как у заказчика). → (подпись, печать)."""
    sign = (cx - 7 * h, line_y - 3.5 * h, cx + 7 * h, line_y + 2 * h)
    r = 4.6 * h
    sx, sy = cx + 4 * h, line_y + 0.5 * h
    return sign, (sx - r, sy - r, sx + r, sy + r)


def _fit(box, width):
    """Рамку — в пределы листа по ширине (печать не уходит за край)."""
    if not width or box[2] <= width - 4:
        return box
    d = box[2] - (width - 4)
    return (box[0] - d, box[1], box[2] - d, box[3])


def _spots(words, height, width=None):
    """words: [(x0, y0, x1, y1, текст)] → (рамка подписи, рамка печати) или None. Координаты — в единицах страницы."""
    got = _from_line(words, height)
    if got:
        sign, stamp = got
        return _fit(sign, width), _fit(stamp, width)
    ours = [w for w in words if re.match(OURS, w[4].strip().lower()) and w[1] > height * 0.55]
    if not ours:
        return None
    a = max(ours, key=lambda w: (w[1], w[0]))  # самый нижний «Перевозчик» — строка подписей
    h = max(a[3] - a[1], 8)
    sig_line = [w for w in words if w[4].lower().startswith('подпис') and w[1] > a[1] and abs(w[0] - a[0]) < 90]
    mp = [w for w in words if re.match(r'^м\.?п\.?$', w[4].strip().lower()) and a[1] - 2 * h < w[1] < a[1] + 6 * h
          and w[0] > a[0] - 20]
    # 1.12 (заявка «Ракеты»): «ИСПОЛНИТЕЛЬ», а ниже строка «______\______\» — подпись на черте, а не справа от слова
    line = [w for w in words if re.search(r'_{3,}', w[4]) and a[1] < w[1] < a[1] + 8 * h and a[0] - 60 < w[0] < a[2] + 200]
    if sig_line:
        s = sig_line[0]
        sign = (s[2] + 6, s[1] - 4.5 * h, s[2] + 6 + 14 * h, s[3] + 1.5 * h)
    elif line:
        u = min(line, key=lambda w: (w[1], w[0]))
        cx = (u[0] + min(u[2], u[0] + 14 * h)) / 2  # на первой черте (подпись), а не над «\ФИО\»
        sign, stamp = _on_line(cx, u[3], h)
        return _fit(sign, width), _fit(stamp, width)
    else:
        sign = (a[2] + 8, a[1] - 2 * h, a[2] + 8 + 14 * h, a[3] + 4 * h)
    # печать — правее подписи, заходит на её край (как ставят от руки); у «М.П.» — если оно правее подписи
    r = 4.6 * h
    cx = max(sign[2] + 1.5 * h, (mp[0][0] + mp[0][2]) / 2 if mp else 0)
    cy = (sign[1] + sign[3]) / 2
    return _fit(sign, width), _fit((cx - r, cy - r, cx + r, cy + r), width)


def drawn_lines(page):
    """1.12 (заявка «Ракеты»): черта для подписи бывает нарисованной линией, а не «____» — даём её как слово «____»."""
    out = []
    try:
        for d in page.get_drawings():
            r = d['rect']
            if r.height < 3 and r.width > 40 and r.y0 > page.rect.height * 0.55:
                out.append((r.x0, r.y1 - 9, r.x1, r.y1, '________'))
    except Exception:
        pass
    return out


def sign_pdf(data, marks=True):
    """→ (байты PDF, '') или (None, причина). marks=False — без подписи и печати, только оговорка (для печатного пакета)."""
    import pymupdf as fitz
    sign, stamp = _imgs()
    if marks and not sign and not stamp:
        return None, 'не загружены подпись и печать («⚙️ Ещё» → «🖋 Подпись и печать»)'
    doc = fitz.open(stream=data, filetype='pdf')
    placed = False
    for page in reversed(doc):
        text_words = [w[:5] for w in page.get_text('words')]
        scanned = not text_words
        if scanned:
            from utils.pdf_sign_scan import words as scan_words, scan_fields, sign_fields
            text_words = scan_words(page)
            fields = scan_fields(text_words, page)
            if not fields:  # старые сканы с «Перевозчик» / «Исполнитель» без нашей фамилии
                spots = _spots(text_words, page.rect.height, page.rect.width)
                fields = [spots] if spots else []
            if fields:
                sign_fields(page, fields, marks, sign, stamp, text_words)
                placed = True
            continue
        from utils.pdf_sign_scan import scan_fields, sign_fields
        fields = scan_fields(text_words, page)
        if fields:  # та же логика, что у сканов: все поля с «Наволоцкий» рядом с подписью
            sign_fields(page, fields, marks, sign, stamp, text_words)
            placed = True
            continue
        from utils.pdf_sign_cell import cell_spots  # 9.12: вынесено — файл > 200 строк
        cell = cell_spots(page)  # 9.12: наши реквизиты в ячейке таблицы — ставим в её свободное место
        spots = cell or _spots(text_words + drawn_lines(page), page.rect.height, page.rect.width)
        if spots and not cell:
            try:  # 3.12: подпись с печатью левее, оговорка — справа от них (в ячейке — не двигаем: граница таблицы слева)
                from utils.sign_terms import shift_left
                spots = shift_left(page, spots[0], spots[1])
            except Exception:
                pass
        if not cell:  # 9.12: правила дали место на тексте или не нашли — пустое место / Яндекс GPT
            from utils.sign_free import choose
            spots = choose(page, spots)
        if spots:
            if marks and stamp:
                page.insert_image(fitz.Rect(*spots[1]), filename=stamp, overlay=True)
            if marks and sign:  # подпись — поверх печати, как ручкой
                page.insert_image(fitz.Rect(*spots[0]), filename=sign, overlay=True)
            try:  # 2.12: условие «Армады» мелко рядом с подписью (utils/sign_terms)
                from utils.sign_terms import put_note
                put_note(page, spots[0], (spots[1],), bottom=bool(cell))  # в ячейке — оговорка внизу листа
            except Exception:
                pass
            out = doc.tobytes()
            doc.close()
            return out, ''
    if placed:
        out = doc.tobytes()
        doc.close()
        return out, ''
    doc.close()
    return None, 'не нашёл в заявке место подписи перевозчика («Перевозчик» / «Исполнитель» внизу)'


def word_to_pdf(path):
    """Word → PDF через LibreOffice, если он есть на сервере; нет — None."""
    import shutil
    import subprocess
    import tempfile
    soffice = shutil.which('soffice') or shutil.which('libreoffice')
    if not soffice:
        return None
    out = tempfile.mkdtemp()
    subprocess.run([soffice, '--headless', '--convert-to', 'pdf', '--outdir', out, path], timeout=120,
                   capture_output=True)
    pdf = os.path.join(out, os.path.splitext(os.path.basename(path))[0] + '.pdf')
    return open(pdf, 'rb').read() if os.path.exists(pdf) else None


def sign_file(path):
    """→ (байты, расширение, '') или (None, '', причина)."""
    ext = os.path.splitext(path)[1].lower()
    data = open(path, 'rb').read()
    if ext == '.pdf':
        out, why = sign_pdf(data)
        return out, '.pdf', why
    if ext in ('.jpg', '.jpeg', '.png'):
        from utils.pdf_sign_img import sign_image  # 9.12: вынесено — файл > 200 строк
        out, why = sign_image(data)
        return out, '.jpg', why
    if ext in ('.doc', '.docx', '.rtf'):
        pdf = word_to_pdf(path)
        if pdf is None:
            return None, '', 'Word подписать не могу (на сервере нет LibreOffice) — пришлите заявку в PDF'
        out, why = sign_pdf(pdf)
        return out, '.pdf', why
    return None, '', f'файл {ext} подписать не могу — пришлите PDF или фото'


def print_copy(path):
    """Заявка для печатного пакета (Евгений 8.12: «без подписи и печати, но с оговоркой, которая есть на факсимильной
    заявке») → PDF-байты или None. Подпись и печать вы ставите сами на бумаге; оговорка (условия «Армады») уже напечатана.
    Не нашли место подписи — заявка как есть, без оговорки."""
    import pymupdf
    ext = os.path.splitext(path)[1].lower()
    if ext in ('.doc', '.docx', '.rtf'):
        data = word_to_pdf(path)
    elif ext == '.pdf':
        data = open(path, 'rb').read()
    elif ext in ('.jpg', '.jpeg', '.png'):
        with pymupdf.open(stream=open(path, 'rb').read(), filetype=ext.lstrip('.')) as img:
            return img.convert_to_pdf()
    else:
        return None
    if not data:
        return None
    out, _ = sign_pdf(data, marks=False)
    return out or data
