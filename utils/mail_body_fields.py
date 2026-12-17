"""Дополнение заявки по телу письма (17.12, Евгений: «бот читал письмо полностью, анализировал текст и дополнял заявку»).

Правила уже читают вложение. В теле письма заказчик часто уточняет/исправляет: подачу (8:00 вместо 9:00),
маршрут, требования к машине, подпись/контакт. Здесь берём только новые строки письма (без цитаты), не затираем
человеческие правки в карточке и явно помечаем, что пришло из тела письма.
"""
import datetime
import re

MONTHS = {'января': 1, 'февраля': 2, 'марта': 3, 'апреля': 4, 'мая': 5, 'июня': 6,
          'июля': 7, 'августа': 8, 'сентября': 9, 'октября': 10, 'ноября': 11, 'декабря': 12}
DATE_WORD = re.compile(r'(?<!\d)(\d{1,2})\s+(января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)(?:\s+(20\d{2}))?', re.I)
TIME = re.compile(r'(?<!\d)([01]?\d|2[0-3])\s*[,.:]\s*([0-5]\d)(?!\d)')


def _lines(body):
    """Только новые строки письма: цитату («>», «писал(а)») и подпись-цитату пропускаем."""
    out = []
    for raw in str(body or '').splitlines():
        line = raw.rstrip()
        if re.match(r'\s*-{2,}.*(Original|Исходное|Пересылаемое)', line, re.I):
            break
        if line.lstrip().startswith('>') or re.match(r'.*(писал|wrote).*:\s*$', line.strip(), re.I):
            continue
        out.append(line)
    return out


def _body_date(lines, fallback):
    for line in lines:
        for d, mon, y in DATE_WORD.findall(line):
            try:
                day, month = int(d), MONTHS[mon.lower()]
                year = int(y) if y else (fallback.year if isinstance(fallback, datetime.date) else datetime.date.today().year)
                return datetime.date(year, month, day)
            except ValueError:
                continue
    return None


def _body_time(lines):
    for line in lines:
        if not re.search(r'подач|погрузк|загрузк|заезд', line, re.I):
            continue
        m = TIME.search(line)
        if m:
            return f'{int(m.group(1)):02d}:{m.group(2)}'
    return ''


def _route(lines):
    for line in lines:
        m = re.match(r'\s*маршрут\s*:\s*(.+)', line, re.I)
        if not m:
            continue
        parts = re.split(r'\s+[–—]\s+|\s+-\s+', m.group(1).strip(), maxsplit=1)
        if len(parts) == 2 and parts[0].strip() and parts[1].strip():
            return parts[0].strip(' "«»'), parts[1].strip(' "«»')
    return '', ''


def _customer(lines):
    text = '\n'.join(lines)
    pos = text.lower().rfind('с уважением')
    seg = text[pos:] if pos >= 0 else text
    m = re.search(r'(ООО|ИП|АО|ЗАО|ПАО)\s*[«"\']?([А-ЯЁA-Z0-9][^"»\'\n,;]{1,80})', seg)
    if not m:
        return ''
    name = m.group(2).strip()
    name = re.sub(r'\s+(ген\.?|генеральный|директор|транспортно|тел\.?|моб\.?).*$', '', name, flags=re.I).strip()
    return f'{m.group(1)} «{name}»' if name else ''


def _requirements(lines):
    out = []
    for line in lines:
        low = line.lower()
        if re.search(r'открыт\w*\s+борт|высот|негабарит|тент|реф|борт', low) and not re.search(r'маршрут|адрес', low):
            v = line.strip(' .')
            if v and v not in out:
                out.append(v)
    return out


def _signature_contact(lines):
    """Контакт из подписи (после «С уважением») — а не первый телефон из адреса/контакта на выгрузке."""
    text = '\n'.join(lines)
    pos = text.lower().rfind('с уважением')
    if pos < 0:
        return '', ''
    seg = text[pos:pos + 600]
    try:
        from utils import mail_contact
        return mail_contact.parse(seg)
    except Exception:
        return '', ''


def _unload_contact(lines):
    """Контакт на выгрузке из соседнего письма: «контакт на …» → имя и телефон в одной строке/рядом."""
    text = '\n'.join(lines)
    phone_re = re.compile(r'(?:\+7|8)[\s\-(]*\d{3}[\s\-)]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}')
    for m in re.finditer(r'контакт\s+на\b[^\n]{0,100}', text, re.I):
        seg = text[m.start():m.start() + 700]
        if re.match(r'.*контакт\s+на\s+(погрузк|загрузк)', seg[:160], re.I):
            continue
        ph = phone_re.search(seg)
        if not ph:
            continue
        line_start = seg.rfind('\n', 0, ph.start()) + 1
        line_end = seg.find('\n', ph.end())
        line = seg[line_start:line_end if line_end >= 0 else len(seg)]
        name = line[:ph.start() - line_start] if ph.start() >= line_start else ''
        name = re.sub(r'^[\s*•—\-–,.;:]+|[\s*•—\-–,.;:]+$', '', name)
        name = re.sub(r'^(моб\.?|тел\.?|телефон|контакт)\s*:?\s*', '', name, flags=re.I).strip()
        if not name:
            prev = [x.strip(' *•—\\-–,.;:') for x in seg[:line_start].splitlines() if x.strip(' *•—\\-–,.;:')]
            name = prev[-1] if prev else ''
        phone = ph.group().strip()
        if name and len(name) <= 80:
            return f'{name} {phone}'.strip()
        try:
            from utils import mail_contact
            nm, pn = mail_contact.parse(seg)
            if pn:
                return ' '.join(x for x in (nm, pn) if x).strip()
        except Exception:
            pass
    return ''


def enrich(fields, body, client_name=''):
    """fields (после чтения вложения) + тело письма → новые поля. Тело письма — источник уточнений."""
    out = dict(fields or {})
    lines = _lines(body)
    if not lines:
        return out
    date = _body_date(lines, out.get('date'))
    if date:
        out['date'] = date
        out['date_from'] = 'mail_body'
    time = _body_time(lines)
    if time:
        out['time'] = time
        out['time_from'] = 'mail_body'
    load, unload = _route(lines)
    if load:
        out['load'] = load
        out['load_from'] = 'mail_body'
    if unload:
        out['unload'] = unload
        out['unload_from'] = 'mail_body'
    body_customer = _customer(lines)
    if client_name:
        out['customer'] = str(client_name)
        out['customer_from'] = 'client_card'
    elif body_customer and (not out.get('customer') or re.search(r'код\s+ати|["«]?\s*ac[- ]?hoba', str(out.get('customer')), re.I)):
        out['customer'] = body_customer
        out['customer_from'] = 'mail_body'
    reqs = requirements = _requirements(lines)
    if reqs:
        out['requirements'] = '; '.join(reqs)
        out['requirements_from'] = 'mail_body'
    uc = _unload_contact(lines)
    if uc:
        out['unload_contact'] = uc
        out['unload_contact_from'] = 'mail_thread'
    return out
