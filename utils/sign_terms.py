"""Условие «Армады» при подписании чужой заявки (Евгений 2.12: «как мне записать условия в заявку, которую присылают
на подпись?» → «делай»). Подпись с оговоркой — акцепт на иных условиях (ст. 443 ГК): заказчик выдал груз и не возразил —
условие принято. Ставим мелко рядом с подписью на PDF и пишем в письме-ответе."""

TERM = ('Штрафы, наложенные на перевозчика или водителя из-за непредоставления грузоотправителем перевозочных '
        'документов, возмещает заказчик.')
NOTE = 'Подписано с условием: ' + TERM
# 2.12 (Евгений: «в письме нужна ссылка на закон о подписании с оговоркой»)
LAW = ('Основание: подписание с оговоркой — согласие на иных условиях, то есть новая оферта (п. 1 ст. 443 ГК РФ); '
       'передача груза к перевозке после получения этого письма — её акцепт (п. 3 ст. 438 ГК РФ). '
       'Гражданский кодекс РФ, часть первая: https://www.consultant.ru/document/cons_doc_LAW_5142/')


def _taken(page, extra=()):
    """Занятые места: текст и картинки страницы (кроме скана на весь лист) и наши подпись/печать."""
    import pymupdf as fitz
    out = [fitz.Rect(b[:4]) for b in page.get_text('blocks')]  # 11.12: любой текст — занято (раньше крупный блок
    # (мелкий шрифт бланка) выпадал, и оговорка ложилась поверх него)
    return out + [fitz.Rect(*r) for r in extra]


def shift_left(page, sign, stamp, need=150, most=140):
    """3.12 (Евгений: «можно было печать с подписью левее сдвинуть, а оговорку справа»; «ничего страшного, если
    заденут слова») — двигаем подпись и печать влево, пока справа от печати не влезет оговорка столбиком. Слова
    задевать можно; нельзя — на печать/картинки заказчика и за левый край."""
    import re
    import pymupdf as fitz
    # 3.12 (Евгений: «М.П. — место печати!») — есть «М.П.» возле подписи: печать центром на него, больше не двигаем
    cy = (sign[1] + sign[3]) / 2
    mp = [w for w in page.get_text('words') if re.match(r'^м\.?\s?п\.?$', w[4].strip().lower())
          and abs((w[1] + w[3]) / 2 - cy) < (sign[3] - sign[1]) * 1.5 and sign[0] - 150 < w[0] < sign[2] + 150]
    if mp:
        m = min(mp, key=lambda w: abs((w[0] + w[2]) / 2 - (sign[0] + sign[2]) / 2))
        r = (stamp[2] - stamp[0]) / 2
        # 11.12 (заявка Мирончука): центр — на «М.П.», но чуть правее, чтобы не закрыть слово «Перевозчик»
        mx, my = (m[0] + m[2]) / 2 + 0.9 * (sign[3] - sign[1]) / 6, (m[1] + m[3]) / 2
        return sign, (mx - r, my - r, mx + r, my + r)
    area = page.rect.width * page.rect.height
    pics = []
    try:
        pics = [fitz.Rect(i['bbox']) for i in page.get_image_info() if fitz.Rect(i['bbox']).get_area() < area * 0.5]
    except Exception:
        pass
    # «даже если печать найдёт на подпись — ничего страшного»: печать заходит на подпись на ~40 % своей ширины
    over = max(0.0, min((stamp[2] - stamp[0]) * 0.4, stamp[0] - sign[0]))
    stamp = (stamp[0] - over, stamp[1], stamp[2] - over, stamp[3])
    best = 0
    for dx in range(5, most + 1, 5):
        a, b = fitz.Rect(sign) + (-dx, 0, -dx, 0), fitz.Rect(stamp) + (-dx, 0, -dx, 0)
        if a.x0 < 20 or b.x0 < 20 or any(a.intersects(p) or b.intersects(p) for p in pics):
            break
        best = dx
        if page.rect.width - 15 - b.x1 >= need:
            break
    move = lambda r: (r[0] - best, r[1], r[2] - best, r[3])  # noqa: E731
    return move(sign), move(stamp)


def _spot(page, sign_box, extra=(), w=240, h=34):
    """Пустое место рядом с подписью: под ней, над ней, слева, справа; потом нижнее и верхнее поля листа."""
    import pymupdf as fitz
    pr = page.rect
    taken = _taken(page, (sign_box,) + tuple(extra))
    x0 = max(20, min(sign_box[0], pr.width - w - 20))
    cands = []
    for e in extra:  # справа от печати — столбиком (Евгений 3.12)
        right = max(e[2], sign_box[2]) + 4
        if pr.width - 15 - right >= 90:
            col = fitz.Rect(right, min(e[1], sign_box[1]) + 4, pr.width - 15, min(max(e[3], sign_box[3]) + 10, pr.height - 4))
            mid = (sign_box[1] + sign_box[3]) / 2  # текст над серединой подписи — начинаем столбик ниже него
            col.y0 = max([col.y0] + [t.y1 + 2 for t in taken if t.intersects(col) and t.y1 < mid + 4
                                     and t not in [fitz.Rect(*sign_box), fitz.Rect(*e)]])
            cands.append(col)
    cands += [fitz.Rect(x0, sign_box[3] + 2, x0 + w, sign_box[3] + 2 + h),
             fitz.Rect(x0, sign_box[1] - 2 - h, x0 + w, sign_box[1] - 2),
             fitz.Rect(sign_box[0] - 6 - w, sign_box[1], sign_box[0] - 6, sign_box[1] + h),
             fitz.Rect(sign_box[2] + 6, sign_box[1], sign_box[2] + 6 + w, sign_box[1] + h)]
    low = max([r.y1 for r in taken if r.y0 < pr.height - 5] + [0])  # ниже всего текста — нижнее поле
    cands.append(fitz.Rect(20, low + 2, pr.width - 20, low + 2 + h * 0.6))
    top = min([r.y0 for r in taken] + [pr.height])
    cands.append(fitz.Rect(20, top - 2 - h * 0.6, pr.width - 20, top - 2))
    for r in cands:
        r = fitz.Rect(r)
        if r.x0 >= 5 and r.y0 >= 3 and r.x1 <= pr.width - 5 and r.y1 <= pr.height - 3 \
                and not any(r.intersects(t) for t in taken):
            return r
    return None


def put_note(page, sign_box, extra=(), bottom=False):
    """3.12 (Евгений, скрин заявки Мирончука: оговорка легла на текст) — мелко в ПУСТОЕ место рядом с подписью
    (PyMuPDF); места нет нигде — в самый низ листа поверх белой подложки."""
    import pymupdf as fitz
    rect = None if bottom else _spot(page, sign_box, extra)  # bottom: 9.12 (Евгений) — оговорка всегда внизу листа
    if rect is None:
        pr = page.rect
        rect = fitz.Rect(20, pr.height - 32, pr.width - 20, pr.height - 4)  # 11.12: две строки, не одна в 4,5 пт
        page.draw_rect(rect, color=None, fill=(1, 1, 1), overlay=True)
    size = 7.0
    while size >= 5.0:  # не влезло — мельче
        spare = page.insert_htmlbox(rect, f'<p style="font-size:{size}px;color:#333">{NOTE}</p>')
        spare = spare[0] if isinstance(spare, tuple) else spare
        if spare >= 0:
            return rect
        size -= 1
    return rect
