"""Строка услуги в счёте и акте и сроки оплаты (Евгений 25.11).

«Транспортные услуги бортовым автомобилем по маршруту: <маршрут>, дата загрузки ДД.ММ.ГГГГ, дата выгрузки ДД.ММ.ГГГГ,
а/м <госномер>, вод. <водитель>, Договор-заявка №<номер> от <дата>» (номера нет — «Б/Н»). Количество — отдельно
(1 «услуга.»), НДС — нет (АУСН → without_nds). Тип кузова — по машине (bot_settings 'bodies', по умолчанию Борт).
"""
import datetime
import re

TERMS = [('5', '5 раб. дней'), ('7', '7 раб. дней'), ('10', '10 раб. дней'), ('30c', '30 дней'), ('0', 'Без срока')]


def zayavka_no(text):
    """(номер, дата) договора-заявки из текста; номера нет — ('Б/Н', дата)."""
    t = ' '.join((text or '').split())
    m = re.search(r'(?i)заявк\w*\s*№\s*([\w./\-]+)\s*от\s*(\d{1,2}[./]\d{1,2}[./]\d{2,4})', t)
    if m:
        return m.group(1).strip('.'), m.group(2).replace('/', '.')
    m = re.search(r'(?i)заявк\w*.{0,120}?от\s*[«"_\s]*(\d{1,2})[»"_\s]*(\d{1,2})[_\s]*(\d{4})', t)
    if m:
        return 'Б/Н', f'{int(m.group(1)):02d}.{int(m.group(2)):02d}.{m.group(3)}'
    m = re.search(r'(?i)заявк\w*\s*от\s*(\d{1,2}[./]\d{1,2}[./]\d{2,4})', t)
    return ('Б/Н', m.group(1)) if m else ('Б/Н', '')


INSTR = {'борт': 'бортовым автомобилем', 'тент': 'тентованным автомобилем', 'рефрижератор': 'рефрижератором',
         'изотерм': 'изотермическим фургоном', 'фургон': 'фургоном', 'каблук': 'малотоннажным фургоном'}


def line(route, load_date, unload_date, car, driver, body='Борт', number='Б/Н', number_date=''):
    # 30.11: легковая — тип не пишем; остальные — «услуги чем» (Евгений: «а в счёте не нужно склонять?» → «Да»)
    b = str(body or 'Борт').strip()
    kind = '' if b.lower().startswith(('легков', '-', '—')) else ' ' + INSTR.get(b.lower(), b)
    parts = [f'Транспортные услуги{kind} по маршруту: {" ".join((route or "—").split())}',
             f'дата загрузки {load_date}' if load_date else '', f'дата выгрузки {unload_date}' if unload_date else '',
             f'а/м {car}' if car else '', f'вод. {driver}' if driver else '',
             f'Договор-заявка №{number} от {number_date}' if number != 'Б/Н' else
             (f'Договор-заявка Б/Н от {number_date}' if number_date else '')]
    return ', '.join(p for p in parts if p)


def position(text, amount):
    return {'positionName': text[:1000], 'unitCode': 'услуга.', 'ndsKind': 'without_nds', 'price': float(amount),
            'quantity': 1, 'totalAmount': float(amount)}


def due_date(term, start):
    """Срок оплаты: '7' — 7 рабочих дней (пн–пт), '30c' — 30 календарных, '0' — без срока (None)."""
    if term in (None, '', '0'):
        return None
    if term.endswith('c'):
        return start + datetime.timedelta(days=int(term[:-1]))
    d, left = start, int(term)
    while left:
        d += datetime.timedelta(days=1)
        if d.weekday() < 5:
            left -= 1
    return d


def term_hint(text):
    """Как в заявке написан срок оплаты — показать админу при выборе (не решаем за него)."""
    t = ' '.join((text or '').split())
    m = re.search(r'(?i)(срок\w*\s*(и\s*условия\s*)?оплат\w*|услови\w*\s*(и\s*форма\s*)?оплат\w*|'
                  r'оплат\w*\s*(производится|по\s*оригинал)).{0,160}', t)
    if not m:  # 1.12 (Мирончук): «10 000р. без НДС по оригиналу счета, акта… 5-7 р/д» — без слов «срок/условия оплаты»
        m = re.search(r'(?i)(?:\d[\d\s]*р?\.?\s*(?:без|с)\s+НДС\s+)?по\s+оригинал\w*.{0,200}?\d{1,2}(?:\s*[-–]\s*\d{1,2})?'
                      r'\s*(?:р\.?\s*/\s*д|б\.?\s*/\s*д|банк\w*\s+дн\w*|раб\w*\s+дн\w*)', t)
    if not m:
        return ''
    # 1.12: в календарь попадали «ФИО водителя и телефон … Паспортные данные» (ГЕОТЕХ), «.Ответственность: …» (Ракета)
    cut = re.split(r'(?i)\s*(?:ФИО\b|паспорт|водител\w*\s*:|водительск|транспортн\w*\s+средств|\.?\s*ответственност|'
                   r'\s\*\s|\s\d\)\s)', m.group(0))[0]
    return cut.strip(' ,;.')[:200]


def term_days(text):
    """1.12: дней на оплату из условия заявки: «5 б/д», «5–7 р/д», «10 банковских дней» → 5 / 7 / 10 (берём больший)."""
    m = re.search(r'(?i)(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?\s*(?:б\.?\s*/?\s*д|р\.?\s*/?\s*д|банк\w*|раб\w*|рабоч\w*|'
                  r'дн(?:я|ей|ь)\b)',
                  text or '')
    return int(m.group(2) or m.group(1)) if m else None


def unload_date(text):
    """Дата выгрузки из текста заявки (первая дата после «выгрузк/разгрузк»), иначе ''."""
    t = ' '.join((text or '').split())
    m = re.search(r'(?i)(выгрузк|разгрузк)\w*.{0,200}?(\d{1,2})[./](\d{1,2})[./](\d{4})', t)
    return f'{int(m.group(2)):02d}.{int(m.group(3)):02d}.{m.group(4)}' if m else ''
