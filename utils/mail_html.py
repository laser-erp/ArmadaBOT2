"""HTML-письмо по брендбуку АРМАДА 2.0 (Евгений 26.11: «где красивое HTML оформление?» + ссылка на docs/бренд в
armada-perevozki). Шапка: горизонтальный логотип + «ПЕРЕВОЗКИ И ЛОГИСТИКА», красная линия; текст Golos Text → Arial,
Graphite; сумма ExtraBold Graphite (не красный); подпись — тёмный блок «АРМАДА» | красная полоса | панель #F4F4F2,
телефон красным; подвал — реквизиты. Логотип — photo/mail_logo.png внутри письма (cid), без ссылок наружу.
Письмо читается и без картинок: имя компании есть текстом в подписи и подвале."""
import html
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGO = os.path.join(ROOT, 'files', 'brand', 'mail_logo.png')  # своя компания — свой логотип на сервере
if not os.path.exists(LOGO):
    LOGO = os.path.join(ROOT, 'photo', 'mail_logo.png')
GRAPHITE, RED, DEEP, G2, PAPER, LINE = '#292B2D', '#E5242A', '#17191A', '#3C3F42', '#F4F4F2', '#E3E5E5'
FONT = "'Golos Text',Arial,Helvetica,sans-serif"
from utils import company  # noqa: E402
SHORT = company.get('short')
FOOTER = f'{company.get("name")} · ИНН {company.get("inn")} · КПП {company.get("kpp")} · {company.get("domain")}'


def logo():
    return open(LOGO, 'rb').read() if os.path.exists(LOGO) else None


def _para(text):
    out = []
    for block in re.split(r'\n\s*\n', text.strip()):
        safe = html.escape(block).replace('\n', '<br>')
        safe = re.sub(r'(Сумма: )([^<]+)', rf'\1<span style="font-size:20px;font-weight:800;color:{GRAPHITE}">\2</span>',
                      safe)
        out.append(f'<p style="margin:0 0 14px">{safe}</p>')
    return ''.join(out)


def _line(x, first):
    x = html.escape(x)
    if first:
        return f'<div style="font-weight:bold;font-size:14px;color:{GRAPHITE}">{x}</div>'
    if re.search(r'\+?\d[\d\s()-]{8,}', x):  # телефон — красным, ссылкой
        tel = re.sub(r'[^\d+]', '', x)
        return f'<div><a href="tel:{tel}" style="color:{RED};font-weight:bold;text-decoration:none">{x}</a></div>'
    return f'<div style="color:{G2}">{x}</div>'


def etrn_block():
    """8.12 (Евгений): «работаем с ЭТрН + наш идентификатор» — фирменная плашка под подписью (красная полоса слева, как в подписи)."""
    from utils import mail_sign
    return (f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;margin-top:14px;'
            f'font-family:{FONT}"><tr><td style="background:{RED};width:3px;font-size:0;line-height:0">&nbsp;</td>'
            f'<td style="padding:8px 14px;border:1px solid {LINE};border-left:0;font-size:12px;line-height:1.55;color:{G2}">'
            f'Работаем с <b style="color:{GRAPHITE}">ЭТрН</b> (ЭПД). Наш оператор — <b style="color:{GRAPHITE}">Точка</b>.<br>'
            f'Идентификатор участника: '
            f'<span style="font-weight:bold;color:{GRAPHITE};letter-spacing:0.4px;word-break:break-all">{mail_sign.ETRN_ID}</span>'
            f'</td></tr></table>')


def signature(sign):
    from utils import mail_sign
    etrn = mail_sign.ETRN_ID in sign
    lines = [x for x in sign.split('\n') if x.strip() and mail_sign.ETRN_ID not in x]  # строка про ЭТрН — отдельной плашкой
    greet = lines.pop(0) if lines and lines[0].rstrip(',').lower() in ('с уважением', 'с наилучшими пожеланиями') else ''
    panel = ''.join(_line(x, i == 0) for i, x in enumerate(lines))
    return (f'<div style="margin:0 0 10px;color:{GRAPHITE}">{html.escape(greet)}</div>' if greet else '') + f'''
<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;font-family:{FONT}">
<tr><td style="background:{DEEP};padding:16px 22px;vertical-align:middle">
<span style="color:#FFFFFF;font-size:18px;font-weight:bold;letter-spacing:0.5px">{SHORT}</span></td>
<td style="background:{RED};width:5px;font-size:0;line-height:0">&nbsp;</td>
<td style="background:{PAPER};padding:12px 20px;vertical-align:middle;font-size:13px;line-height:1.5">{panel}</td>
</tr></table>''' + (etrn_block() if etrn else '')


def _items(items):
    """📎 строки вложений с тонкими разделителями (образец Евгения 26.11)."""
    if not items:
        return ''
    rows = ''.join(f'<tr><td style="padding:9px 4px 9px 14px;border-bottom:1px solid {LINE};font-size:16px;color:{GRAPHITE}">'
                   f'📎&nbsp; {html.escape(x)}</td></tr>' for x in items)
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 16px">{rows}</table>'


def _outro(text):
    safe = _para(text)
    return re.sub(r'(срок — )(до \d{2}\.\d{2}\.\d{4})', r'\1<b>\2</b>', safe)


def render(body, sign, has_logo, items=None, outro=''):
    head = (f'<img src="cid:logo" alt="{SHORT}" height="36" style="display:block;border:0;height:36px;width:auto">'
            if has_logo else f'<span style="font-size:22px;font-weight:800;color:{GRAPHITE}">{SHORT}</span>')
    return f'''<!doctype html><html><head><meta charset="utf-8"></head>
<body style="margin:0;padding:0;background:{PAPER}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{PAPER};padding:24px 0">
<tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#FFFFFF;
font-family:{FONT};font-size:15px;line-height:1.4;color:{GRAPHITE}">
<tr><td style="padding:22px 28px 14px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td style="vertical-align:middle">{head}</td>
<td align="right" style="vertical-align:middle;font-size:10px;letter-spacing:1px;color:#8A8F93">ПЕРЕВОЗКИ И ЛОГИСТИКА</td>
</tr></table></td></tr>
<tr><td style="padding:0 28px"><div style="height:2px;background:{RED};font-size:0;line-height:0">&nbsp;</div></td></tr>
<tr><td style="padding:22px 28px 8px">{_para(body)}{_items(items)}{_outro(outro) if outro else ''}</td></tr>
<tr><td style="padding:6px 28px 26px">{signature(sign)}</td></tr>
<tr><td style="padding:12px 28px;border-top:1px solid {LINE};font-size:11px;color:#8A8F93">{html.escape(FOOTER)}</td></tr>
</table>
<div style="font-family:{FONT};font-size:11px;color:#8A8F93;padding-top:10px">Документы — во вложении.
Есть вопрос — просто ответьте на это письмо.</div>
</td></tr></table></body></html>'''
