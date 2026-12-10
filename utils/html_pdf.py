"""HTML → PDF (A4) через PyMuPDF Story — кириллица из встроенных шрифтов, без LibreOffice (2.12: авансовый отчёт,
путевой лист, письмо о зачёте). Евгений 2.12: «почему письма не в фирменном стиле?» → бланк по брендбуку АРМАДА 2.0,
как в письмах (utils/mail_html): логотип + «ПЕРЕВОЗКИ И ЛОГИСТИКА», красная линия, текст графитом, реквизиты внизу."""
import io
import os

from utils.mail_html import FOOTER, GRAPHITE, LINE, LOGO, RED

CSS = (f'body{{font-family:sans-serif;font-size:10pt;color:{GRAPHITE}}} '
       f'h1{{font-size:14pt;text-align:center;margin:0 0 6pt 0;color:{GRAPHITE}}} '
       'h2{font-size:11pt;margin:10pt 0 4pt 0} table{border-collapse:collapse;width:100%} '
       f'td,th{{border:0.5pt solid {LINE};padding:3pt;font-size:9pt;vertical-align:top}} th{{background:#F4F4F2}} '
       '.r{text-align:right} .s{font-size:8pt;color:#8A8F93} .n{border:none}')


def _head():
    if not os.path.exists(LOGO):
        return ''
    return (f'<table><tr><td class="n" style="border:none"><img src="{os.path.basename(LOGO)}" height="30"></td>'
            '<td class="n" style="border:none;text-align:right;font-size:7pt;color:#8A8F93;vertical-align:middle">'
            'ПЕРЕВОЗКИ И ЛОГИСТИКА</td></tr></table>'
            f'<div style="height:1.5pt;background:{RED};margin:2pt 0 10pt 0"></div>')


def render(html, brand=True):
    """→ байты PDF. brand — фирменная шапка на первой странице и реквизиты внизу каждой."""
    import pymupdf as fitz
    body = (_head() + html) if brand else html
    story = fitz.Story(html=body, user_css=CSS, archive=fitz.Archive(os.path.dirname(LOGO)))
    buf = io.BytesIO()
    writer = fitz.DocumentWriter(buf)
    box = fitz.paper_rect('a4')
    more = 1
    while more:
        dev = writer.begin_page(box)
        more, _ = story.place(box + (40, 30, -40, -46))
        story.draw(dev)
        writer.end_page()
    writer.close()
    if not brand:
        return buf.getvalue()
    doc = fitz.open(stream=buf.getvalue(), filetype='pdf')
    for page in doc:  # подвал: тонкая линия + реквизиты, как в письме
        y = page.rect.height - 32
        page.draw_line((40, y), (page.rect.width - 40, y), color=(0.89, 0.9, 0.9), width=0.5)
        page.insert_htmlbox(fitz.Rect(40, y + 3, page.rect.width - 40, y + 20),
                            f'<p style="font-size:6.5pt;color:#8A8F93;text-align:center">{FOOTER}</p>')
    out = doc.tobytes()
    doc.close()
    return out


def rub(x):
    v = round(float(x or 0), 2)
    s = f'{v:,.2f}'.replace(',', ' ').replace('.', ',')
    return s[:-3] if s.endswith(',00') else s
