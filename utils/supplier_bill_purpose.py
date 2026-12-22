"""Назначение платежа по счёту поставщика (11.12: Евгений — «бот должен понимать, за что счёт, и читать
назначение платежа»; по СЗУК счёт был за теплоснабжение, а бот писал просто «Оплата по счёту»).
Берём предмет из самого счёта: строка «Назначение платежа», иначе первая услуга из таблицы
«Товары (работы, услуги)»."""
import re

MONTHS = {'янв': 1, 'фев': 2, 'мар': 3, 'апр': 4, 'ма': 5, 'июн': 6,
          'июл': 7, 'авг': 8, 'сен': 9, 'окт': 10, 'ноя': 11, 'дек': 12}
HEAD = re.compile(r'(?i)(?:товары\s*\(?\s*работы,?\s*услуги\s*\)?|наименовани[ея]\s+(?:работ|услуг|товаров)[^\n]*)')
BODY_END = re.compile(r'(?i)^\s*(?:итого|всего\s+к\s+оплате|всего\s+наименований)')
LABEL = re.compile(r'(?i)^(?:начислено|зач[её]т\s+аванса|задолженность(?:\s+по\s+пени)?|авансовый\s+плат[её]ж|оплата)\s+')
COLUMNS = re.compile(r'(?i)^(?:№|кол-?во|ед\.?|цена|сумма|товары.*|наименование.*)$')


def date_short(value):
    """«10 декабря 2026 г.» → «10.12.2026» — как принято в назначении платежа (иное оставляем как есть)."""
    s = (value or '').strip()
    m = re.search(r'(\d{1,2})\s+([а-яё]{3,})\.?\s+(\d{4})', s, re.I)
    if m and m.group(2)[:3].lower() in MONTHS:
        return f'{int(m.group(1)):02d}.{MONTHS[m.group(2)[:3].lower()]:02d}.{m.group(3)}'
    m = re.search(r'(\d{1,2})\.(\d{1,2})\.(\d{2,4})', s)
    if m:
        year = m.group(3) if len(m.group(3)) == 4 else '20' + m.group(3)
        return f'{int(m.group(1)):02d}.{int(m.group(2)):02d}.{year}'
    return s


BAD_ITEM = re.compile(r'(?i)^\W*(?:необходимо|указать|указывать|внимание|поле|см\.?|смотри)\b')


def _quoted_purpose(t):
    """16.12 (ЗСД: «за " НЕОБХОДИМО»): в счёте бывает приписка «В платежном поручении в поле
    "НАЗНАЧЕНИЕ ПЛАТЕЖА" НЕОБХОДИМО УКАЗЫВАТЬ: "ПОПОЛНЕНИЕ ЛИЦЕВОГО СЧЕТА ..."» — берём то, что в кавычках
    после такой приписки, а не слово «НЕОБХОДИМО». → строка или ''."""
    m = re.search(r'(?i)назначени[ея]\s+платежа', t)
    if not m:
        return ''
    tail = t[m.start():m.start() + 500]
    if not re.search(r'(?i)необходимо|указывать|указать|внимание', tail):
        return ''
    quoted = [q.strip(' .,:;') for q in re.findall(r'"([^"\n]{5,200})"', tail)]
    for q in reversed(quoted):  # обычно последняя кавычка — сам текст назначения
        if re.search(r'(?i)назначени[ея]\s+платежа', q):
            continue
        if BAD_ITEM.match(q):
            continue
        return re.sub(r'№\s*:\s*', '№ ', ' '.join(q.split()))
    return ''


def what(text):
    """Предмет счёта: текст из приписки «…НЕОБХОДИМО УКАЗЫВАТЬ: "…"», иначе «Назначение платежа: …»,
    иначе первая услуга из таблицы счёта."""
    t = text or ''
    if 'Контур.Диадок' in t:
        m = re.search(r'(?is)Право\s+использования.{0,320}?месяц\w*', t)
        if m:
            return ' '.join(m.group(0).split())[:160]
    q = _quoted_purpose(t)
    if q:
        return q[:160]
    m = re.search(r'(?i)назначение\s+платежа\s*:?\s*([^\n]{5,200})', t)
    if m:
        cand = ' '.join(m.group(1).split()).strip(' "' + "'")
        if cand and not BAD_ITEM.match(cand):
            return cand[:160]
    head = HEAD.search(t)
    if not head:  # без таблицы услуг предмет не угадываем (в письме может быть что угодно)
        return ''
    lines = [l.strip(' ,.;') for l in t[head.end():].splitlines()]
    first = None
    for i, line in enumerate(lines):
        if BODY_END.match(line):
            break
        s = LABEL.sub('', line)
        if len(s) < 4 or COLUMNS.match(s) or not re.match(r'[А-ЯЁA-Zа-яёa-z]', s):
            continue
        if re.fullmatch(r'[\d\s.,×x%№-]+', s):
            continue
        first = s
        for nxt in lines[i + 1:i + 3]:  # название услуги может переноситься на следующую строку
            if BODY_END.match(nxt) or not re.match(r'[а-яё]', nxt):
                break
            first += ' ' + nxt
            if len(first) > 90:
                break
        break
    return re.sub(r'\s+г\.?$', '', ' '.join((first or '').split()))[:160]


def purpose(rec):
    """Назначение для банка: номер и дата счёта + за что (из счёта) + НДС."""
    day = date_short(rec.get('date') or '')
    if rec.get('no'):
        head = f'Оплата по счёту № {rec["no"]} от {day}'
    else:
        head = f'Оплата: {rec.get("subject") or rec.get("who") or "по счёту"}'
    item = re.sub(r'(?i)^оплата\s+', '', (rec.get('what') or '').strip()).strip(' ."')
    if item and BAD_ITEM.match(item):  # 16.12: «НЕОБХОДИМО…» — не предмет платежа
        item = ''
    if not item:  # запасной вариант — из темы письма («Счет на оплату проезда по ЗСД» → «проезд по ЗСД»)
        subj = re.sub(r'(?i)^(?:fw|fwd|re):\s*', '', (rec.get('subject') or '').strip()).strip(' .')
        subj = re.sub(r'(?i)^сч[её]т\s+на\s+оплату\s+', '', subj).strip(' .')
        if subj and not BAD_ITEM.match(subj) and subj.lower() != (rec.get('who') or '').lower():
            item = subj
    if item:
        item = re.sub(r'№\s*:\s*', '№ ', item)  # «№:0836804» → «№ 0836804»
        if re.match(r'(?i)^за\s', item):
            head += ' ' + item[:1].lower() + item[1:]
        else:
            if item.isupper():  # «ПОПОЛНЕНИЕ ЛИЦЕВОГО СЧЕТА…» → «пополнение лицевого счета…»
                item = item.lower()
            else:
                first = item.split()[0]
                if len(first) > 3 and first[:1].isupper() and not first.isupper():
                    item = item[:1].lower() + item[1:]
            head += f' за {item}'
    nds = str(rec.get('nds') or '').strip()
    res = head + (f'. В т.ч. НДС {nds} руб.' if nds and not re.search(r'(?i)^без\s+ндс', nds) else '. Без НДС')
    return re.sub(r'[«»]', '', res)
