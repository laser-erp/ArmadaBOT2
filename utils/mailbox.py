"""Почтовый ящик заявок (Евгений 25.11: «а кто тогда будет смотреть почту?» → ящик info@armada.sx, сервер
mail.armada.sx — MX переделали 25.11). Только ЧИТАЕМ: письма не удаляем, не отмечаем прочитанными (BODY.PEEK).
Ящик и пароль — config.IMAP_USER / IMAP_PASSWORD (info@armada.sx). Какие письма уже видели — по UID."""
import datetime
import email
import imaplib
import os
import re
import ssl
from email.utils import parseaddr, parsedate_to_datetime
from email.header import decode_header, make_header

import config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXT = ('.pdf', '.doc', '.docx', '.xls', '.xlsx', '.rtf', '.jpg', '.jpeg', '.png', '.heic', '.txt')


def settings():
    # 25.11: читаем info@ (IMAP_*), отправляем с buh@ (SMTP_*, utils/mailer.py) — ящики разные, не путаем
    user = getattr(config, 'IMAP_USER', '')
    password = getattr(config, 'IMAP_PASSWORD', '')
    host = getattr(config, 'IMAP_HOST', '') or ('imap.mail.ru' if user.endswith(('@mail.ru', '@bk.ru', '@inbox.ru', '@list.ru'))
                                                else 'mail.' + user.split('@')[-1] if '@' in user else '')
    return host, user, password


def _host(user):
    return getattr(config, 'IMAP_HOST', '') or ('imap.mail.ru' if user.endswith(('@mail.ru', '@bk.ru', '@inbox.ru', '@list.ru'))
                                                else 'mail.' + user.split('@')[-1] if '@' in user else '')


def boxes():
    """25.11 (Евгений: «а если будут писать на buh@armada.sx») — читаем оба ящика: info@ (IMAP_*) и buh@ (SMTP_*)."""
    out = []
    for u, p in (('IMAP_USER', 'IMAP_PASSWORD'), ('SMTP_USER', 'SMTP_PASSWORD')):
        user, password = getattr(config, u, ''), getattr(config, p, '')
        if user and password and user not in [b[1] for b in out]:
            out.append((_host(user), user, password))
    return out


def enabled():
    return bool(boxes())


def _text(value):
    """Заголовок письма → строка. 16.12: при сыром не-ASCII заголовке email отдаёт email.header.Header —
    его нельзя сериализовать в JSON (падало чтение почты: «пустой ответ процесса чтения почты»)."""
    if value is None:
        return ''
    if not isinstance(value, (str, bytes)):
        try:
            value = str(value)
        except Exception:
            return ''
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return str(value or '')


def _connect(box_settings=None):
    """1.12 (Евгений: «почему почтовый сервер не отвечает?»): каждый вход — замер по шагам в files/mail_probe.csv
    (utils/mail_probe): имя сервера → подключение+TLS → вход. Где оборвалось и сколько секунд шло — видно по строкам."""
    from utils import mail_probe
    host, user, password = box_settings or settings()
    probe = mail_probe.Probe(host, user)
    try:
        with probe.step('dns'):
            import socket
            socket.getaddrinfo(host, 993)
        try:
            with probe.step('ssl993'):
                box = imaplib.IMAP4_SSL(host, 993, ssl_context=ssl.create_default_context(), timeout=30)
        except Exception:
            with probe.step('tls143'):
                box = imaplib.IMAP4(host, 143, timeout=30)
                box.starttls(ssl_context=ssl.create_default_context())
        with probe.step('login'):
            box.login(user, password)
    finally:
        probe.save()
    return box


def body_text(m):
    """Текст письма без цитаты (25.11: вопрос заказчика в ответ на счёт — показать админу)."""
    part = next((p for p in m.walk() if p.get_content_type() == 'text/plain' and not p.get_filename()), None)
    if part is None:
        html = next((p for p in m.walk() if p.get_content_type() == 'text/html'), None)
        raw = html.get_payload(decode=True).decode(html.get_content_charset() or 'utf-8', 'replace') if html else ''
        raw = re.sub(r'(?is)<(style|head|script)\b.*?</\1\s*>', ' ', raw)  # 7.12: CSS Билайна/Авито — не текст
        raw = re.sub(r'<br\s*/?>|</p>|</div>', '\n', raw)
        text = re.sub(r'<[^>]+>', '', raw)
    else:
        text = part.get_payload(decode=True).decode(part.get_content_charset() or 'utf-8', 'replace')
    # 26.11: Roundcube пишет ответ ПОД цитатой — цитату (">") и строку «… писал(а) 25.11.2026 23:24:» пропускаем,
    # текст и над, и под цитатой оставляем. Обрываем только на «-----Исходное сообщение-----» (дальше — старое письмо).
    import html as _html
    text = _html.unescape(text)  # 1.12: «&lt;», «&#x1f4ce;» из HTML-писем — обычным текстом
    lines = []
    for line in text.splitlines():
        if re.match(r'\s*(-{2,}|_{3,}).*(Original|Исходное|Пересылаемое)', line):
            break
        # 1.12 (ответ «Ракеты» из Яндекс Почты с телефона): цитата без «>» начинается с «Кому: …» / «From: …» /
        # «08:12, 1 декабря 2026 г., "ООО «АРМАДА»" <info@armada.sx>:» — дальше наше же письмо
        if re.match(r'\s*(Кому|To|От|From|Отправлено|Sent)\s*:', line) and lines \
                or re.search(r'\d{4}.*<[^>]+@[^>]+>\s*:\s*$', line) \
                or re.match(r'\s*-- ?\s*$', line):
            break
        if line.lstrip().startswith('>') or re.match(r'.*(писал|wrote).*:\s*$', line.strip()):
            continue
        lines.append(line)
    out = '\n'.join(lines)
    # 7.12 (Авито: «@media only screen{html{min-height…}}» в чате) — CSS в тексте письма убираем
    # 14.12 (uid 281 «Крафт-Пакеты…»): прежние regex с вложенными квантификаторами уходили в
    # катастрофический бэктрекинг, держали GIL и вешали весь бот на 100% CPU. Заменено на линейные.
    for _ in range(3):
        out = re.sub(r'@media[^{]{0,500}\{', ' ', out)
    out = re.sub(r'\{[^{}]*:[^{}]*\}', ' ', out)
    out = re.sub(r'[.#][A-Za-z_][A-Za-z0-9_\-]{1,}\s*(?=[{,])', ' ', out)
    return re.sub(r'\n{3,}', '\n\n', re.sub(r'[ \t]{2,}', ' ', out)).strip()[:1500]


def _full_text(m):
    """Весь текст письма (все части, без обрезки) — для письма с настройками API Почты (utils/pochta_token)."""
    out = []
    for p in m.walk():
        if p.get_content_type() in ('text/plain', 'text/html'):
            raw = p.get_payload(decode=True) or b''
            out.append(re.sub(r'<[^>]+>', ' ', raw.decode(p.get_content_charset() or 'utf-8', 'replace')))
    return '\n'.join(out)


def fetch_new(last_uid, folder_dir, box_settings=None, on_uid=None, imap_folder='INBOX'):
    """(новый last_uid, [{uid, from, subject, files:[(имя, путь)]}]). last_uid None — первый раз: только запомнить.
    on_uid(uid) — вызывается перед разбором каждого письма (14.12: по нему видно, на каком письме завис разбор).

    16.12 (аудит 1.13): за один заход разбираем пачку до 20 новых писем и возвращаем UID **последнего
    обработанного** (а не max(uids)) — остальные заберёт следующий заход (mail_watch ходит циклом),
    и >20 новых писем больше не теряются."""
    box = _connect(box_settings)
    try:
        box.select(imap_folder, readonly=True)
        _, data = box.uid('search', None, 'ALL')
        uids = [int(x) for x in (data[0] or b'').split()]
        if not uids:
            return last_uid or 0, []
        if last_uid is None:
            return max(uids), []
        new = [u for u in uids if u > last_uid][:20]
        if not new:
            return last_uid, []
        out = []
        for uid in new:
            if on_uid is not None:
                on_uid(uid)
            _, msg = box.uid('fetch', str(uid), '(BODY.PEEK[])')
            m = email.message_from_bytes(msg[0][1])
            files = []
            for part in m.walk():
                name = _text(part.get_filename())
                if not name or not name.lower().endswith(EXT):
                    continue
                safe = re.sub(r'[^\w.\-]+', '_', name)[-80:]
                path = os.path.join(folder_dir, f'{uid}_{len(files)}_{safe}')
                with open(path, 'wb') as f:
                    f.write(part.get_payload(decode=True) or b'')
                files.append((name, path))
            out.append({'uid': uid, 'from': _text(m.get('From')), 'subject': _text(m.get('Subject')), 'files': files,
                        'message_id': _text(m.get('Message-ID')), 'reply_to': _text(m.get('Reply-To') or m.get('From')),
                        'in_reply_to': _text(' '.join(x for x in (m.get('In-Reply-To'), m.get('References')) if x)),
                        'body': body_text(m),
                        **({'full': _full_text(m)} if b'pochta.ru' in msg[0][1] else {})})  # 1.12: настройки API Почты
        return new[-1], out
    finally:
        try:
            box.logout()
        except Exception:
            pass

def _norm_subject(v):
    s = _text(v or '').strip()
    while re.match(r'(?i)^\s*(re|fwd?|fw|ответ|пересл)\s*:', s):
        s = re.sub(r'(?i)^\s*(re|fwd?|fw|ответ|пересл)\s*:', '', s).strip()
    return re.sub(r'\s+', ' ', s).lower()


def thread_messages(letter, days=14):
    """Письма переписки (тема + отправитель) из INBOX, новые первыми; у каждого id/ts/body."""
    letter = letter or {}
    user = letter.get('box')
    boxcfg = next((b for b in boxes() if b[1] == user), None) or (boxes()[0] if len(boxes()) == 1 else None)
    out, seen = [], set()
    cur = (letter.get('body') or '').strip()
    cur_id = str(letter.get('message_id') or '')
    if cur:
        out.append({'id': cur_id, 'ts': 0, 'body': cur})
        if cur_id:
            seen.add(cur_id)
    if not boxcfg:
        return out
    try:
        box = _connect(boxcfg)
        try:
            box.select(imap_folder, readonly=True)
            since = (datetime.date.today() - datetime.timedelta(days=days)).strftime('%d-%b-%Y')
            _, data = box.uid('search', None, 'SINCE', since)
            subj = _norm_subject(letter.get('subject'))
            sender = parseaddr(letter.get('from') or letter.get('reply_to') or '')[1].lower()
            got = []
            for uid in (data[0] or b'').split():
                _, msg = box.uid('fetch', uid, '(BODY.PEEK[])')
                m = email.message_from_bytes(msg[0][1])
                if _norm_subject(m.get('Subject')) != subj:
                    continue
                frm = parseaddr(m.get('From') or '')[1].lower()
                rep = parseaddr(m.get('Reply-To') or m.get('From') or '')[1].lower()
                if sender and sender not in (frm, rep):
                    continue
                mid = str(m.get('Message-ID') or '').strip()
                if mid and mid in seen:
                    continue
                txt = (body_text(m) or '').strip()
                if not txt:
                    continue
                try:
                    ts = parsedate_to_datetime(m.get('Date')).timestamp()
                except Exception:
                    ts = 0
                got.append({'id': mid, 'ts': ts, 'body': txt})
                if mid:
                    seen.add(mid)
            got.sort(key=lambda x: x['ts'], reverse=True)
            out.extend(got)
        finally:
            try:
                box.logout()
            except Exception:
                pass
    except Exception:
        import logging
        logging.exception('Почта: не прочитал переписку по письму %s', letter.get('message_id'))
    return out


def thread_bodies(letter, days=14):
    """Тексты писем той же переписки (тема + отправитель), новые первыми."""
    return [x['body'] for x in thread_messages(letter, days) if x.get('body')]
