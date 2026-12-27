"""Заголовки и текст письма (вынесено из mailbox.py 27.12.2026, чтобы файл остался в лимите 200 строк)."""
import re
from email.header import decode_header, make_header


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
