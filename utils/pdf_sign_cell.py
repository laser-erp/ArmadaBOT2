"""Подпись и печать в ячейке таблицы реквизитов (см. cell_spots)."""


def cell_spots(page):
    """9.12 (Евгений, заявка №480 Метпром-Урала: «посмотри, где бот печать нашу поставил»): наши реквизиты — в ячейке таблицы,
    «Перевозчик:» над ней, а нарисованная верхняя граница таблицы принималась за черту подписи — печать ложилась на
    границу и текст. Ячейка есть → подпись и печать в её свободное место под реквизитами. → (подпись, печать) или None."""
    import re

    import pymupdf as fitz
    from utils.pdf_sign import OURS, _on_line
    words = [w[:5] for w in page.get_text('words')]
    ours = [w for w in words if re.match(OURS, w[4].strip().lower()) and w[1] > page.rect.height * 0.55]
    if not ours:
        return None
    a = max(ours, key=lambda w: (w[1], w[0]))
    h = max(a[3] - a[1], 8)
    hor, ver = [], []

    def seg(x0, y0, x1, y1):
        r = fitz.Rect(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        if r.height < 3 and r.width > 40:
            hor.append(r)
        elif r.width < 3 and r.height > 20:
            ver.append(r)

    try:  # границы таблицы бывают линиями, тонкими прямоугольниками и рамкой-прямоугольником
        for d in page.get_drawings():
            for it in d['items']:
                if it[0] == 'l':
                    seg(it[1].x, it[1].y, it[2].x, it[2].y)
                elif it[0] == 're':
                    r = it[1]
                    for e in ((r.x0, r.y0, r.x1, r.y0), (r.x0, r.y1, r.x1, r.y1), (r.x0, r.y0, r.x0, r.y1), (r.x1, r.y0, r.x1, r.y1)):
                        seg(*e)
    except Exception:
        return None
    tops = [r for r in hor if a[3] - 3 <= r.y0 <= a[3] + 3 * h and r.x0 <= a[0] and r.x1 >= a[2]]
    if not tops:
        return None
    top = min(tops, key=lambda r: r.y0).y0
    lefts = [r.x0 for r in ver if r.x0 < a[0] and r.y0 <= top + 3 and r.y1 > top + 3 * h]
    rights = [r.x0 for r in ver if r.x0 > a[2] and r.y0 <= top + 3 and r.y1 > top + 3 * h]
    bottoms = [r.y0 for r in hor if r.y0 > top + 4 * h and r.x0 <= a[0] and r.x1 >= a[2]]
    if not (lefts and rights and bottoms):
        return None
    x0, x1, y1 = max(lefts), min(rights), min(bottoms)
    text = [w[3] for w in words if x0 < (w[0] + w[2]) / 2 < x1 and top < w[1] < y1]
    f = fitz.Rect(x0 + 5, max(text + [top]) + 4, x1 - 5, y1 - 4)  # свободное место под реквизитами
    if f.height < 36 or f.width < 120:
        return None
    k = min(h, f.height / 9.4, f.width / 15.6)  # подпись+печать занимают ≈ 9,2×15,6 «высот строки»
    cx = f.x0 + (f.width - 15.6 * k) / 2 + 7 * k
    line_y = f.y0 + (f.height - 9.2 * k) / 2 + 4.1 * k
    return _on_line(cx, line_y, k)
