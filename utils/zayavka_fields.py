"""Поля из текста заявки (шаг 2 распознавания): дата, погрузка, выгрузка, заказчик, ИНН, ставка, НДС, груз, машина.

Настроено по заявкам Евгения 24.11 (ИП Лунев — PDF, ИП Мирончук и АТП-15 — фото). Заявки у всех разные,
а фото читается с ошибками, поэтому бот всегда показывает найденное админу на проверку. Не нашли — поле пустое.
"""
import datetime
import re

from utils import zayavka_table as tbl

from utils import company  # noqa: E402
from utils.cash_word import is_cash  # 3.12: «безналичный» — не наличные
OUR_INN = company.get('inn')  # ООО «Армада» — в заявке это мы, не заказчик
LAT = str.maketrans('ABEKMHOPCTXYaekmopcxy', 'АВЕКМНОРСТХУаекморсху')  # латиница, похожая на кириллицу (OCR)
DATE = re.compile(r'(?<!\d)(\d{1,2})\s?[./]\s?(\d{1,2})\s?[./]\s?(20\d{2})')
TIME = re.compile(r'(?<!\d)([01]?\d|2[0-3])\s?[:.\-]\s?([0-5]\d)(?!\d)')
CAR = re.compile(r'(?<![А-ЯA-Z])([АВЕКМНОРСТУХABEKMHOPCTYX])\s?(\d{3})\s?([АВЕКМНОРСТУХABEKMHOPCTYX]{2})\s?(\d{2,3})(?!\d)')
MONEY = re.compile(r'(?<![\d/.])(\d{1,3}(?:[  ]\d{3})+|\d{4,7})(?:[.,]\d{2})?\s*(?:р\b|р\.|руб|₽|без|с\s*ндс|в\s*т\.?\s*ч)', re.I)

LOAD = r'адрес\w*\s*(места\s*)?(погрузки|загрузки)|^погрузка(\s+(до|с|в|к)\s+\d{1,2}[:.]\d{2})?\s*:|^\W*заезд[^:]{0,40}:'  # 1.12: «📍 Заезд через АЗС: …»
UNLOAD = r'адрес\w*\s*(места\s*)?(выгрузки|разгрузки)|^выгрузка(\s+(до|с|в|к)\s+\d{1,2}[:.]\d{2})?\s*:'  # 1.12: «Выгрузка до 17:00:»
START = r'подач\w*(\s*(автомобиля|а/м|тс|под\s*погрузку|на\s*погрузку))?|дата\s*(и\s*время\s*)?(погрузки|загрузки)'
PRICE = r'ставк\w*|стоимост\w*\s*перевозк\w*|фрахт'
CARGO = r'наименовани\w*\s*\(?\s*(характер\w*\s*\)?\s*)?груза?(?![а-яё])|^груз\s*:'


def _lines(text):
    return [l.strip(' \t`\'"|') for l in text.splitlines() if l.strip()]


def _after(line, pattern):
    """Хвост строки после подписи: «3. Адрес погрузки 1 г.СПб…» → «г.СПб…»."""
    m = re.search(pattern, line, re.I)
    rest = line[m.end():] if m else ''
    rest = re.sub(r'^[\s\d.:;,)(|\-–—]*', '', rest).strip(' |`\'"')
    return rest if len(rest) >= 3 else ''


def _value(lines, pattern, skip=r'^$'):
    """Значение у подписи: в той же строке, иначе в следующей (пропуская продолжение подписи)."""
    for i, line in enumerate(lines):
        if not re.search(pattern, line, re.I):
            continue
        v = _after(line, pattern)
        if v:
            return v, i
        for nxt in lines[i + 1:i + 3]:
            if not re.search(skip, nxt, re.I):
                return nxt, i
    return '', -1


LABEL = re.compile(r'^\d{1,2}\s*[.)]?\s*[А-ЯЁA-Z]')  # «4. Адрес погрузки 2», «12. Адрес разгрузки»


def _more(value, lines, i):
    """30.11 (Мирончук: «… корпус 9 (выгрузка/» + «загрузка)», маршрут выгрузки на 3 строки): в анкете с номерами
    пунктов адрес переносится на следующие строки — дописываем их до следующего пункта (не больше 3)."""
    if i < 0 or not value or not LABEL.match(lines[i]):
        return value
    j = next((k for k in range(i, min(i + 3, len(lines))) if value in lines[k]), i)
    for nxt in lines[j + 1:j + 4]:
        if LABEL.match(nxt) or ':' in nxt:
            break
        value = f'{value} {nxt}'.replace('/ ', '/')
    return value


ADDR = r'[АAаa]\s*[ДдAaАа]\s*[РрPp]\s*[ЕеEe]\s*[СсCcЕеEe]\s*:'  # «Адрес:», OCR — «Адрее:», «Aapec:»


def _addresses(lines):
    """Таблица «ЗАГРУЗКА | РАЗГРУЗКА» (АТП-15): «Адрес: X | Адрес: Y» в одной строке (фото)
    или «Адрес: X» … «Адрес:» + следующая строка Y отдельными строками (PDF, 24.11)."""
    for i, line in enumerate(lines):
        parts = re.split(r'\|?\s*' + ADDR, line)
        if len(parts) >= 3:
            return parts[1].strip(' |"\''), parts[2].strip(' |"\''), i, i
    head = next((i for i, l in enumerate(lines) if re.match(r'^\W*(ЗАГРУЗКА|ПОГРУЗКА)\b', l, re.I)), None)
    if head is None:
        return '', '', -1, -1
    found = []
    for i in range(head, min(head + 12, len(lines))):
        m = re.search(ADDR, lines[i])
        if not m:
            continue
        v = lines[i][m.end():].strip(' |"\'')
        if not v and i + 1 < len(lines) and not re.search(ADDR, lines[i + 1]):
            v = lines[i + 1].strip(' |"\'')
        found.append((v, i))
        if len(found) == 2:
            return found[0][0], found[1][0], found[0][1], found[1][1]
    return '', '', -1, -1


def _fix_address(a):
    """Частые ошибки OCR в адресах: «1) …», «np.» вместо «пр.», «т.СПБ» вместо «г.СПБ»."""
    a = re.sub(r'^\d\)\s*', '', a)
    a = re.sub(r'\bnp\.', 'пр.', a)
    a = re.sub(r'^(CHG|СНБ|CH6|СПБ|CПб),', 'СПб,', a)  # OCR: «СПб» → «CHG»
    return re.sub(r'^т\.\s?(?=[А-ЯЁ])', 'г.', a)


def _date(text):
    for d, m, y in DATE.findall(text or ''):
        try:
            return datetime.date(int(y), int(m), int(d))
        except ValueError:
            continue  # OCR: «95/11/2026» — ищем дальше
    return None


def _customer(lines, text):
    name = ''
    for line in lines:
        m = re.match(r'заказчик\s*[:\-]?\s*(.+)', line, re.I)
        if m and re.match(r'[«"]?(ИП|ООО|OOO|АО|ЗАО|ПАО|[А-ЯЁ][а-яё]{2,})', m.group(1)) \
                and not re.search(r'обязу|уплачива|имеет право|^(перевозчик|исполнитель|подпись)', m.group(1), re.I):
            name = re.split(r'\s*[`|]|[\s.,;]*[\'"«]?\s*(перевозчик|исполнитель)\b', m.group(1), flags=re.I)[0].strip(' "«»:.,')
            # 1.12 («ООО «Ракета», 119530, г.Москва, … ИНН …»): название — до адреса и реквизитов
            name = re.split(r',\s*(?=\d{6}\b|г\.|город|ИНН|ОГРН|КПП|юр\w*|адрес)', name, flags=re.I)[0].strip(' ,')
            if name.count('«') > name.count('»'):
                name += '»'
            break
    if not name:  # шапка бланка: «ИП Мирончук Константин Олегович» (не мы)
        name = next((l for l in lines[:12] if re.match(r'(ИП|ООО|OOO|АО|ЗАО|ПАО)\s+[«"А-ЯЁ]', l)
                     and not re.search(r'армада', l, re.I)), '')
    name = re.sub(r'\b[O0]{3}\b', 'ООО', name)
    inns = [i for i in re.findall(r'ИНН\D{0,8}(\d{10}|\d{12})(?!\d)', text) if i != OUR_INN]
    return name, (inns[0] if inns else '')


def _price(lines):
    for i, line in enumerate(lines):
        if re.search(PRICE, line, re.I) and not re.search(r'штраф|от\s*стоимост', line, re.I):
            chunk = ' '.join(lines[i:i + 3])
            m = MONEY.search(chunk)
            if m:
                low = chunk.lower()
                with_nds = re.search(r'(?<![а-яёa-z])(с|c|в\s*т\.?\s*ч\.?|включая)\s*ндс', low)
                nds = '' if 'ндс' not in low else ('с НДС' if with_nds and not re.search(r'без\s*ндс', low) else 'без НДС')
                nds = 'наличные' if is_cash(low) else nds
                return int(re.sub(r'\D', '', m.group(1))), nds
    return None, ''


def parse(text):
    lines = _lines(text)
    load, i_load = _value(lines, LOAD)
    unload, i_un = _value(lines, UNLOAD)
    if not (load and unload):
        a, b, i_a, i_b = _addresses(lines)
        if not load and a:
            load, i_load = a, i_a
        if not unload and b:
            unload, i_un = b, i_b
    if not unload:  # OCR испортил подпись: ищем «(выгрузка» в строке
        i_un = next((i for i, l in enumerate(lines) if re.search(r'\(\s*выгрузк', l, re.I)), -1)
        unload = lines[i_un] if i_un >= 0 else ''
        unload = re.sub(r'^.*?(?=[А-ЯЁ][а-яё]+\s+(пр|ул|ш|пер|наб)\b)', '', unload)
    load, unload = _more(load, lines, i_load), _more(unload, lines, i_un)
    load, unload = (_fix_address(x) for x in (load, unload))
    raw = lines
    lines = tbl.mask_personal(raw)  # паспорт, ВУ, «выдан» — не источник даты (30.11: дата выдачи ВУ стала датой рейса)
    start_line, i = _value(lines, START)
    when = _date(' '.join(lines[i:i + 2])) if i >= 0 else None
    t_tbl = ''
    if not when:
        when, t_tbl = tbl.date_time(lines)
    if not when:
        when = next((d for d in map(_date, [l for l in lines if re.search(r'дата', l, re.I)]) if d), None)
    if not when and i_load >= 0:
        when = next((d for d in map(_date, lines[i_load:i_load + 12]) if d), None)
    when = tbl.sane(when, lines) or tbl.request_date(lines)
    t = TIME.search(DATE.sub(' ', start_line)) if start_line else None  # 1.12: «01.12.2026\\…\\12:00» — не «01:12»
    # 15.12 (ЭЗЗ Точки, АртДекор №2): в бланке «15.12.2026 13:00» стоит ПЕРЕД подписью «(дата и время на погрузку)»,
    # а старые правила брали «Дату подписания 14.12.2026 13:26 UTC» → заявка считалась вчерашней и маршрут
    # из заявки не подставлялся. Берём дату/время рядом с подписью «дата и время на погрузку».
    _pog = next((i for i, l in enumerate(raw) if re.search(r'дата\s+и\s+время\s+на\s+погрузк', l, re.I)), -1)
    if _pog >= 0:
        _cand = []
        for _i in range(max(0, _pog - 3), min(len(raw), _pog + 2)):
            _m = DATE.search(raw[_i])
            if _m:
                _cand.append((_i, raw[_i], _m))
        if _cand:
            _i, _l, _m = _cand[-1]
            when = _date(_l)
            _t = TIME.search(_l[_m.end():]) or TIME.search(_l)
            if _t:
                t = _t
    if not t and t_tbl:
        t = TIME.search(t_tbl)
    if not t and when:  # время — в строке, где нашли дату, после самой даты (АТП-15: «25/11/2026 14-00»)
        for l in lines:
            m = DATE.search(l)
            if m and _date(l) == when:
                t = TIME.search(l[m.end():])
                if t:
                    break
    name, inn = _customer(lines, text)
    price, nds = _price(lines)
    if price is None:
        price, nds = tbl.price_words(lines)
    cargo, _ = _value(lines, CARGO, skip=r'тоннаж|объ[её]м|характер')
    if not cargo or re.match(r'(кол|вес|объ[её]м)', cargo, re.I):  # заголовки столбцов — не значение
        cargo = tbl.cargo(lines) or cargo
    car = CAR.search(text.translate(LAT))
    from utils.zayavka_contacts import find as contacts
    load_contact, unload_contact = contacts(lines, i_load, i_un)
    c_load, c_un = tbl.contacts(lines)  # таблица ПОГРУЗКА | РАЗГРУЗКА построчно: n-е «ФИО:»/«Телефон:»
    if c_load and (not load_contact or re.match(r'контакт\w*\s*лиц', load_contact, re.I)):
        load_contact = c_load
    if c_un and (not unload_contact or re.match(r'контакт\w*\s*лиц', unload_contact, re.I)):
        unload_contact = c_un
    return dict(date=when, time=f'{int(t.group(1)):02d}:{t.group(2)}' if t else '', load=load, unload=unload,
                load_contact=load_contact, unload_contact=unload_contact,
                customer=tbl.close_quote(name), inn=inn, price=price, nds=nds, cargo=cargo,
                car=''.join(car.groups()).translate(LAT) if car else '')
