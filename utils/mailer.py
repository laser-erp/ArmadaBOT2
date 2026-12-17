"""Отправка счетов и актов заказчику с buh@armada.sx (Евгений 25.11: «нужно чтобы счета уходили от buh@armada.sx»).
Ящик и пароль — config.SMTP_USER / SMTP_PASSWORD (только на сервере), сервер — mail.<домен> (или SMTP_HOST).
Копия письма — себе же (видно в почте, что и когда ушло)."""
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

import config

from utils import company  # noqa: E402
FROM_NAME = company.get('name')  # 26.11: по брендбуку — прописными


def settings(box='buh'):
    """box='buh' — счета/акты (SMTP_*), 'info' — данные перевозчика (Евгений 26.11: «документы отправляются от
    info@armada.sx»; ящик и пароль — IMAP_USER / IMAP_PASSWORD, тот же сервер)."""
    u, p = ('IMAP_USER', 'IMAP_PASSWORD') if box == 'info' else ('SMTP_USER', 'SMTP_PASSWORD')
    user = getattr(config, u, '')
    host = getattr(config, 'SMTP_HOST', '') or ('mail.' + user.split('@')[-1] if '@' in user else '')
    return host, user, getattr(config, p, '')


def enabled():
    return all(settings())


_TR = dict(zip('абвгдеёжзийклмнопрстуфхцчшщъыьэюя',
               ['a', 'b', 'v', 'g', 'd', 'e', 'e', 'zh', 'z', 'i', 'y', 'k', 'l', 'm', 'n', 'o', 'p', 'r', 's', 't', 'u',
                'f', 'kh', 'ts', 'ch', 'sh', 'shch', '', 'y', '', 'e', 'yu', 'ya']))


def latin(name):
    """«Заказ 17 — документ 1.jpg» → «Zakaz_17_dokument_1.jpg» (имя вложения, которое откроет любая почта)."""
    import re as _re
    out = ''.join(_TR.get(c.lower(), c).capitalize() if c.isupper() else _TR.get(c, c) for c in name)
    out = _re.sub(r'[^A-Za-z0-9._-]+', '_', out).strip('_')
    return _re.sub(r'_+', '_', out) or 'file'


def _copies(user):
    """Кому слать скрытую копию: ящик, с которого уходит письмо, и info@ (IMAP_USER) — одним списком, без повторов."""
    info = getattr(config, 'IMAP_USER', '') or ''
    return ', '.join(dict.fromkeys(a for a in (user, info) if a))


def build(to, subject, body, files, reply_to_id='', parts=None, sign=None, box='buh'):
    """parts=(вступление, [вложения], окончание) — письмо «Документы по заказу» (utils/doc_letter.py)."""
    host, user, _ = settings(box)
    m = EmailMessage()
    m['From'] = formataddr((FROM_NAME, user))
    m['To'] = to
    m['Bcc'] = _copies(user)  # 9.12: копия — в ящик отправителя И в info@ (его читает Евгений; из buh@ письма раньше оседали только в buh@)
    # 26.11: длинная русская тема («…, водитель …») на Python сервера падала при переносе строки заголовка
    # («'ascii' codec can't encode character») — кодируем тему сами, заранее, только ASCII
    from email.header import Header
    import re as _re  # 1.12: служебные пометки бота («· 🔁 распознал заново…») заказчику не уходят
    subject = _re.sub(r'\s*·\s*🔁.*$', '', subject or '').strip()
    m['Subject'] = Header(subject, 'utf-8').encode(linesep=' ')
    m['Message-ID'] = make_msgid(domain=user.split('@')[-1])
    if reply_to_id:  # ответ в ту же переписку
        m['In-Reply-To'] = reply_to_id
        m['References'] = reply_to_id
    m.set_content(body)
    try:  # 26.11: HTML-версия письма с логотипом; текст выше — запасной
        from utils import mail_html, mail_sign
        text, sign = body, sign or mail_sign.text()
        if text.rstrip().endswith(sign):
            text = text.rstrip()[:-len(sign)].rstrip().rstrip('-').rstrip()
        pic = mail_html.logo()
        html = mail_html.render(parts[0], sign, bool(pic), parts[1], parts[2]) if parts else \
            mail_html.render(text, sign, bool(pic))
        m.add_alternative(html, subtype='html')
        if pic:
            m.get_payload()[1].add_related(pic, maintype='image', subtype='png', cid='<logo>',
                                           disposition='inline', filename='logo.png')  # 1.12: iPhone — не «mime-attachment»
    except Exception:
        pass
    import mimetypes
    for name, content in files:  # 26.11: и сканы ТрН (jpg/png/pdf)
        kind = (mimetypes.guess_type(name)[0] or 'application/pdf').split('/')
        safe = latin(name)  # 1.12: русские имена (RFC 2231) почта iPhone показывает «mime-attachment.jpg» — латиницей
        m.add_attachment(content, maintype=kind[0], subtype=kind[1], filename=safe)
    return m


class CustomerEmailDisabled(RuntimeError):
    """Письма заказчику отключены в карточке контрагента АРМАДЫ (17.12)."""


def send(to, subject, body, files, reply_to_id='', parts=None, sign=None, box='buh', kind='manual'):
    """files: [(имя.pdf, байты)]. 465 (SSL), не вышло — 587 (STARTTLS).
    kind — тип письма заказчику (ask/notice/remind/arrive/fail/manual) для галочек «Письма заказчику» в АРМАДЕ."""
    from utils import armada_email  # 17.12: галочки «письма заказчику» в карточке контрагента АРМАДЫ
    if armada_email.blocked(to, kind):
        raise CustomerEmailDisabled('Письма заказчику отключены в АРМАДЕ (карточка контрагента)')
    host, user, password = settings(box)
    m = build(to, subject, body, files, reply_to_id, parts, sign, box)
    ctx = ssl.create_default_context()
    try:
        with smtplib.SMTP_SSL(host, 465, context=ctx, timeout=30) as s:
            s.login(user, password)
            s.send_message(m)
    except (OSError, smtplib.SMTPException) as first:
        try:
            with smtplib.SMTP(host, 587, timeout=30) as s:
                s.starttls(context=ctx)
                s.login(user, password)
                s.send_message(m)
        except (OSError, smtplib.SMTPException):
            raise first
    return m['Message-ID']
