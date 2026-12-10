"""Контакт на загрузке и контакт на выгрузке из заявки (Евгений 24.11: основные данные водителю —
дата и время, адрес загрузки, контакт на загрузке, адрес выгрузки, контакт на выгрузке).

Подпись «Контактное лицо на выгрузке» — по ней; просто «Контактное лицо» / «Тел.» — по месту в заявке:
между адресом загрузки и адресом выгрузки — загрузка, после адреса выгрузки — выгрузка.
Шапка заявки (контакты заказчика) и раздел водителя (ФИО, паспорт, телефон) не берутся.
"""
import re

LABEL = re.compile(r'^(\d+\.\s*)?(доп\w*\s*информац\w*,?\s*)?контакт\w*(\s*лиц\w*)?'
                   r'(\s*на\s*(?P<side>погрузк\w*|загрузк\w*|выгрузк\w*|разгрузк\w*))?\s*[,:]?\s*(тел\w*\.?)?\s*[,:]?\s*'
                   r'|^тел\w*\.?\s*:?\s*', re.I)
PHONE = re.compile(r'(\+7|(?<!\d)8)[\s\-(]*\d{3}[\s\-)]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}')
STOP = re.compile(r'фио\s*водител|телефон\s*водител|данные\s*водител|паспорт|марка\s*(а/м|гос)|реквизит|информация о выделенн', re.I)
LABEL_ONLY = re.compile(r'^(\d+\.\s*)?(дата|адрес|информац|наименован|вид тары|оплата|ставк|марка|фио|требуем|тип|груз)',
                        re.I)


def _sentences(lines):
    """[(номер строки, фраза)] — перенесённые строки склеены («…узнать» + «№ въездных ворот…»)."""
    out = []
    for i, line in enumerate(lines):
        if out and not re.search(r'[.!?:]$', out[-1][1]) and re.match(r'[а-яё№(]', line):
            out[-1] = (out[-1][0], out[-1][1] + ' ' + line)
        else:
            out.append((i, line))
    return out


def find(lines, i_load, i_un):
    """(контакт на загрузке, контакт на выгрузке); i_load / i_un — строки адресов (-1 — не нашли)."""
    start = min([i for i in (i_load, i_un) if i >= 0] or [0])
    sents = _sentences(lines)
    found = {}
    for k, (idx, s) in enumerate(sents):
        if idx < start:
            continue
        if STOP.search(s):
            break
        m = LABEL.match(s)
        if m and m.group(0).strip():
            value = s[m.end():].strip(' ,.:;|`\'"')
            if not value and k + 1 < len(sents) and not LABEL_ONLY.match(sents[k + 1][1]) \
                    and not STOP.search(sents[k + 1][1]):
                value = sents[k + 1][1]
            side = (m.group('side') or '').lower()
        elif PHONE.search(s) and re.search(r'[А-ЯЁ][а-яё]{2,}', s):
            value, side = s, ''
        else:
            continue
        if not value or LABEL_ONLY.match(value):
            continue
        if side.startswith(('погруз', 'загруз')):
            key = 'load'
        elif side:
            key = 'unload'
        else:
            key = 'unload' if i_un >= 0 and idx > i_un else 'load'
        found.setdefault(key, value[:300])
    return found.get('load', ''), found.get('unload', '')
