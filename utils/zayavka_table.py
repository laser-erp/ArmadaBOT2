"""Заявки с таблицей, развёрнутой построчно (30.11, ООО «ГЕОТЕХНОЛОГИЯ СПБ»): дата и контакты пар «ПОГРУЗКА | РАЗГРУЗКА»,
груз в таблице «заголовки подряд — значения подряд», ставка «8400 (прописью), без НДС», защита даты от паспорта и ВУ.
Подключено в utils/zayavka_fields.py; ничего не нашли — пусто, старые правила работают как раньше."""
import datetime
import re

PERSONAL_HEAD = re.compile(r'паспорт|водительск\w*\W*(удостовер\w*)?|удостоверени\w+\s*личности', re.I)
PERSONAL_LINE = re.compile(r'выдан|дата\s*выдачи|дата\s*рождени|рожд\.', re.I)
DATE = re.compile(r'(?<!\d)(\d{1,2})\s?[./]\s?(\d{1,2})\s?[./]\s?(20\d{2})')
HEAD = re.compile(r'^\W*(ПОГРУЗКА|ЗАГРУЗКА)\W*$', re.I)
PHONE = re.compile(r'(\+7|(?<!\d)[78])[\s\-(]*\d{3}[\s\-)]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}')


def mask_personal(lines):
    """Строки паспорта, водительского удостоверения, «выдан», «дата рождения» — пустыми (номера строк те же)."""
    out = list(lines)
    for i, line in enumerate(lines):
        if PERSONAL_HEAD.search(line) and re.search(r'(паспорт\w*|водительск\w*)[^.]{0,25}:|^(\d+\.\s*)?паспорт', line, re.I):
            out[i] = ''
            for j in range(i + 1, min(i + 4, len(lines))):
                if lines[j].rstrip().endswith(':') and not re.search(r'выдан|удостовер', lines[j], re.I):
                    break
                out[j] = ''
        elif PERSONAL_LINE.search(line):
            out[i] = ''
    return out


def request_date(lines):
    """Дата заявки: «… № 110387 от 30.11.2026»."""
    for line in lines[:15]:
        m = re.search(r'\bот\s*[«"_ ]*' + DATE.pattern, line, re.I)
        if m:
            try:
                return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            except ValueError:
                pass
    return None


def sane(when, lines):
    """Дата не раньше даты заявки больше чем на год (а без даты заявки — не старше 366 дней от сегодня)."""
    if not when:
        return None
    ref = request_date(lines) or datetime.date.today()
    return when if when >= ref - datetime.timedelta(days=366) else None


def _block(lines):
    """Строки после заголовков «ПОГРУЗКА» + «РАЗГРУЗКА» (подряд), до таблицы груза."""
    for i, l in enumerate(lines[:-1]):
        if HEAD.match(l) and re.match(r'^\W*(РАЗГРУЗКА|ВЫГРУЗКА)\W*$', lines[i + 1], re.I):
            end = next((k for k in range(i + 2, len(lines)) if re.search(r'наименовани\w*\s*и?\s*характер', lines[k], re.I)), len(lines))
            return lines[i + 2:min(end, i + 40)]
    return []


def _values(block, label):
    """Значения у меток по порядку: «ФИО:» + следующая строка (или хвост той же строки)."""
    out = []
    for k, l in enumerate(block):
        m = re.match(label + r'\s*:?\s*(.*)$', l, re.I)
        if not m:
            continue
        v = m.group(1).strip(' ,;')
        if not v and k + 1 < len(block):
            v = block[k + 1].strip(' ,;')
        out.append(v)
    return out


def date_time(lines):
    """(дата, время) из «Дата, время» в блоке погрузки (1-я метка — погрузка)."""
    vals = _values(_block(lines), r'дата\W*(?:и\s*)?время')
    m = DATE.search(vals[0]) if vals else None
    if not m:
        return None, ''
    try:
        d = datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None, ''
    t = re.search(r'(?<!\d)([01]?\d|2[0-3])\s?[:.\-]\s?([0-5]\d)(?!\d)', vals[0][m.end():])
    return d, f'{int(t.group(1)):02d}:{t.group(2)}' if t else ''


def contacts(lines):
    """(погрузка, выгрузка): n-е «ФИО:» и n-й «Телефон:» блока — 1-е к погрузке, 2-е к разгрузке; пусто — если пар нет."""
    block = _block(lines)
    fio, tel = _values(block, r'фио'), _values(block, r'тел(?:ефон)?\.?')
    if len(fio) < 2 or len(tel) < 2:
        return '', ''
    return tuple(', '.join(x for x in (fio[n], tel[n]) if x and not x.endswith(':')) for n in (0, 1))


def _places(v):
    n = int(v) if v.isdigit() else 0
    return 'место' if n % 10 == 1 and n % 100 != 11 else 'места' if n % 10 in (2, 3, 4) and n // 10 % 10 != 1 else 'мест'


def cargo(lines):
    """Таблица груза: заголовки подряд («Наименование и характер груза / Кол-во мест / Вес / Объем …»), затем значения подряд."""
    i = next((k for k, l in enumerate(lines) if re.match(r'наименовани\w*\s*и?\s*характер\w*\s*груза?$', l, re.I)), -1)
    if i < 0:
        return ''
    heads = 1
    for l in lines[i + 1:i + 12]:
        if re.match(r'(кол|вес|объ[её]м|требуем|комплект|тип\b|транспорта$)', l, re.I):
            heads += 1
        else:
            break
    j = i + heads  # заголовок «Требуемый тип / транспорта» занимает 2 строки, «транспорта» — не столбец
    vals = lines[j:j + 8]
    names = [re.sub(r'\s+', ' ', l) for l in lines[i:j]]
    parts = [vals[0]] if vals else []
    for n, v in zip([x for x in names[1:] if not re.match(r'транспорта$', x, re.I)], vals[1:]):
        if re.match(r'(кол|вес|объ[её]м)', n, re.I) and v.strip('—-– '):
            unit = {'кол': _places(v), 'вес': 'т', 'объ': 'м³'}[n[:3].lower().replace('ё', 'е')]
            parts.append(f'{v} {unit}')
    return ', '.join(parts)


def price_words(lines):
    """«Согласованная ставка за перевозку:» + «8400 (Восемь тысяч …), без НДС» → (8400, 'без НДС')."""
    for i, line in enumerate(lines):
        if re.search(r'ставк\w*|стоимост\w*\s*перевозк\w*|фрахт', line, re.I) and not re.search(r'штраф|от\s*(согласованн\w*\s*)?(ставк|стоимост)', line, re.I):
            chunk = ' '.join(lines[i:i + 3])
            m = re.search(r'(?<![\d/.])(\d{1,3}(?:[  ]\d{3})+|\d{3,7})\s*\(\s*[А-ЯЁа-яё]', chunk)
            if m:
                low = chunk.lower()
                nds = '' if 'ндс' not in low else ('с НДС' if re.search(r'(?<![а-яё])(с|в\s*т\.?\s*ч\.?|включая)\s*ндс', low)
                                                   and not re.search(r'без\s*ндс', low) else 'без НДС')
                return int(re.sub(r'\D', '', m.group(1))), nds
    return None, ''


def close_quote(name):
    """«ООО «ГЕОТЕХНОЛОГИЯ СПБ» — вернуть закрывающую кавычку, срезанную при очистке."""
    return name + '»' if name.count('«') > name.count('»') else name
