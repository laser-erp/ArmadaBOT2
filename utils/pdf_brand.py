"""Подпись, печать и логотип на PDF счёта/акта (Евгений 25.11: «подпись, логотип и печать должен ставить бот»).
Картинки — files/brand/{logo,sign,stamp}.png (загружает админ в боте). Нет картинок — PDF без изменений.
Места ищем по тексту документа Точки: подпись — над строкой «______» у «Получатель/Исполнитель/Руководитель»,
печать — рядом, логотип — на счёте слева от названия компании (как у Точки), на акте — сверху, не на тексте (29.11)."""
import os

DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'files', 'brand')


def _img(name):
    p = os.path.join(DIR, name + '.png')
    return p if os.path.exists(p) else None


def _left_rect(fitz, logo, x, y, h, max_w=200):
    """Рамка под логотип, прижатая влево: ширина — по пропорциям картинки (иначе PyMuPDF ставит её по центру)."""
    from PIL import Image
    w0, h0 = Image.open(logo).size
    return fitz.Rect(x, y, x + min(max_w, h * w0 / h0), y + h)


def _with_logo_left(doc, logo, fitz):
    """Как у Точки, когда логотип включён: логотип слева, название компании и «Получатель» сдвинуты вправо.
    Страницу не уменьшаем: шапку слева (до правой суммы) переносим вправо на ширину логотипа, остальное — как было."""
    page = doc[0]
    hits = [r for r in page.search_for('Получатель') if r.y1 < 90]
    w, h = page.rect.width, page.rect.height
    if hits:
        top, bottom = 22, hits[0].y1 + 6  # низ шапки (под «Получатель»)
    else:  # 29.11 акт: шапка — верхние строки текста (название организации и что под ним)
        blocks = sorted((b for b in page.get_text('blocks') if b[4].strip()), key=lambda b: b[1])
        if not blocks:
            return doc
        first = blocks[0][1]
        bottom = max(b[3] for b in blocks if b[1] < first + 24) + 6
        top = max(10, first - 6)
        if bottom - top < 20:
            bottom = top + 30
    split = w / 2                      # справа — сумма / номер документа, их не трогаем
    box = _left_rect(fitz, logo, 34, top, bottom - top - 4, max_w=90)
    shift = box.width + 12
    new = fitz.open()
    for i, src in enumerate(doc):
        out = new.new_page(width=w, height=h)
        if i:
            out.show_pdf_page(out.rect, doc, i)
            continue
        below, right, left = fitz.Rect(0, bottom, w, h), fitz.Rect(split, 0, w, bottom), fitz.Rect(0, 0, split - shift, bottom)
        out.show_pdf_page(below, doc, 0, clip=below)
        out.show_pdf_page(right, doc, 0, clip=right)
        out.show_pdf_page(left + (shift, 0, shift, 0), doc, 0, clip=left)
        out.insert_image(box, filename=logo, overlay=True)
    doc.close()
    return new


def _logo_top(doc, logo, fitz, need=36):
    """Логотип в левый верхний угол так, чтобы не лёг на текст: есть пустая полоса над первым текстом — туда;
    нет — страница чуть уменьшается и опускается (≈6 %), логотип — в освободившуюся полосу."""
    page = doc[0]
    top = min((b[1] for b in page.get_text('blocks') if b[4].strip()), default=page.rect.height)
    if top - 14 >= need:
        h = min(50, top - 16)
        page.insert_image(_left_rect(fitz, logo, 34, top - 6 - h, h), filename=logo, overlay=True)
        return doc
    w, h = page.rect.width, page.rect.height
    band = 52
    new = fitz.open()
    for i in range(len(doc)):
        out = new.new_page(width=w, height=h)
        if i:
            out.show_pdf_page(out.rect, doc, i)
            continue
        out.show_pdf_page(fitz.Rect(0, band, w, h), doc, 0)  # пропорции сохраняются, по центру
        out.insert_image(_left_rect(fitz, logo, 34, 12, band - 16), filename=logo, overlay=True)
    doc.close()
    return new


def apply(pdf_bytes, kind='bill', signed=True):
    """signed=False — только логотип (1.12, Евгений: печать оригиналов — «без печати, но с логотипом; подпись тоже не
    нужна» — подпись и печать ставят от руки). В письмах заказчику (сканы) — как было: подпись, печать, логотип."""
    sign, stamp, logo = (_img('sign'), _img('stamp'), _img('logo')) if signed else (None, None, _img('logo'))
    if not (sign or stamp or logo):
        return pdf_bytes
    import pymupdf as fitz
    doc = fitz.open(stream=pdf_bytes, filetype='pdf')
    page = doc[-1]

    def has_image(pg, rect):
        """Уже есть картинка в этом месте (поставили в банке вручную / банк сам) — не дублируем."""
        return any(fitz.Rect(i['bbox']).intersects(rect) for i in pg.get_image_info())
    line = None
    for word in ('Исполнитель', 'Получатель:', 'Руководитель', 'Поставщик'):
        hits = page.search_for(word)
        if hits:
            line = hits[-1]
            break
    if line is not None:
        x0, y = line.x1 + 8, line.y0 - 22
        if has_image(page, fitz.Rect(x0 - 10, y - 30, x0 + 200, y + 90)):
            sign = stamp = None
        if sign:
            page.insert_image(fitz.Rect(x0 + 5, y - 16, x0 + 125, y + 44), filename=sign, overlay=True)  # над линией
        if stamp:
            page.insert_image(fitz.Rect(x0 + 70, y - 30, x0 + 190, y + 90), filename=stamp, overlay=True)
    if logo and kind == 'act' and not has_image(doc[0], fitz.Rect(20, 10, 260, 60)):
        # 29.11 (Евгений: «он должен сдвигать текст и ставить в угол левый как на счёте») — как на счёте
        doc = _with_logo_left(doc, logo, fitz)
    elif logo and not has_image(doc[0], fitz.Rect(20, 10, 130, 70)):
        # 25.11 (Евгений: «слева от названия компании, как в варианте от Точки») — счёт
        doc = _with_logo_left(doc, logo, fitz)
    out = doc.tobytes()
    doc.close()
    return out
