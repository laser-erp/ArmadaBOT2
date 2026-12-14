"""Реквизиты заказчика для счёта/акта (Евгений 25.11: «не подставляются реквизиты заказчика в счёте!!!»).

Берём из текста заявки (раздел «Реквизиты» — блок заказчика, до наших реквизитов) или из текста, который вставил
админ (карточка предприятия). Наши (ООО «Армада», ИНН 7802655283, р/с в Точке) — не берём.
Поля как у банка (SecondSide): kpp, legalAddress, accountId («р/с/БИК»), bankName, bankCorrAccount.
"""
import re

from utils import company as _co  # noqa: E402  (здесь есть своя функция company)
OUR_INN = _co.get('inn')
OUR_RS = _co.get('rs')

# 10.12: адрес, склеенный из двух («… к. 1 Фактический адрес: …» или «… к. 1 Адрес фактический: …») —
# так писал прежний парсер карточки; Почта такой адрес не признаёт годным (UNDEF_06).
GLUE = re.compile(r'(?i)\s*(?:фактич\w*\.?\s+адрес|адрес\s*:?\s*фактич\w*)')


def glued(addr):
    """Похоже, что в адрес попал второй адрес (или подпись «Фактический адрес»)."""
    return bool(GLUE.search(addr or ''))


def merge_contacts(old, extra):
    """Что из карточки записать в память о заказчике: новое — если пусто (сохранённое админ мог поправить),
    а почтовый адрес — ещё и если сохранённый склеен (10.12: иначе чистый адрес из новой карточки не вставал)."""
    return {k: v for k, v in (extra or {}).items()
            if v and (not (old or {}).get(k) or (k == 'post_address' and glued(old.get(k))))}


def _join_digits(text):
    """«40702 810 0 3234 0005888» → «40702810032340005888» (OCR и PDF разбивают номера пробелами).
    25.11: таблица Word («БИК | 044525…», «Адрес регистрации | 193313…») — ячейки через « | » → «: »."""
    text = re.sub(r'\s*[|\t]\s*', ': ', text or '')
    return re.sub(r'(?<=\d)[ \u00a0](?=\d)', '', text)


def _block(text, inn):
    """Кусок текста с реквизитами заказчика: от «Заказчик» (последнего перед его ИНН) до наших реквизитов."""
    t = _join_digits(text or '')
    i = t.find(inn) if inn else -1
    if i < 0:
        return t
    start = t.rfind('Заказчик', 0, i)
    start = start if start >= 0 and i - start < 1500 else max(0, i - 700)
    ends = [p for p in (t.find(OUR_INN, i), t.find(_co.get('address_mark'), i), t.find(OUR_RS, i)) if p > 0]
    if not ends and OUR_INN not in t:  # 30.11: карточка только заказчика (Мирончук) — реквизиты далеко от ИНН
        return t[start:]
    return t[start:min(ends) if ends else i + 900]


def parse(text, inn=''):
    b = _block(text, inn)
    one = ' '.join(b.split())
    out = {}
    m = re.search(r'(?i)ИНН\s*/\s*КПП\s*:?\s*\d{10}\s*/\s*(\d{9})', one) or re.search(r'(?i)КПП\s*:?\s*(\d{9})', one)
    if m:
        out['kpp'] = m.group(1)
    m = re.search(r'(?i)ОГРН\w*\s*:?\s*(\d{13}|\d{15})(?!\d)', one)
    if m:
        out['ogrn'] = m.group(1)
    m = re.search(r'(?i)БИК\D{0,15}?(04\d{7})(?!\d)', one)
    bik = m.group(1) if m else ''
    m = re.search(r'(?i)(?:[кk]\s*/\s*[сc]\w*|корр?\.?\s*сч\w*|корр\w*)\D{0,12}(301\d{17})', one)
    if m:
        out['bankCorrAccount'] = m.group(1)
    rs = [x for x in re.findall(r'(?<!\d)(40[5-8]\d{17})(?!\d)', one) if x != OUR_RS]
    alone = [ln.strip(' .:;|—-') for ln in b.splitlines()]  # 1.12: фото таблицы — подписи потерялись, числа остались
    if not out.get('kpp'):  # КПП: 4 цифры региона/инспекции + «01» + 3 цифры (668501001)
        out.update({'kpp': x for x in alone if re.fullmatch(r'\d{4}0[1-9]\d{3}', x) and not x.startswith('04')})
    if not bik:
        bik = next((x for x in alone if re.fullmatch(r'04\d{7}', x)), '')
    if not out.get('bankCorrAccount'):
        out.update({'bankCorrAccount': x for x in alone if re.fullmatch(r'301\d{17}', x)})
    if rs and bik:
        out['accountId'] = f'{rs[0]}/{bik}'
    # 14.12 (карточка АртДекор): «р/с 40702810335260000113 в Филиал «Центральный» Банка ВТБ (ПАО) в г. Москве» — банк в этой же строке
    mb = re.search(r'(?i)р\s*/\s*с\s*\d{20}\s+в\s+([^\n]+)', b)
    if mb:
        out['bankName'] = ' '.join(mb.group(1).split()).strip(' ,.:')[:160]
    lines = b.replace('Название банка:', '\n').splitlines()
    for i, line in enumerate(lines):  # строка с банком: «ФИЛИАЛ … АО "АЛЬФА-БАНК"»
        if out.get('bankName'):
            break
        if re.search(r'(?i)Банка\s+России|Главном\s+управлении|ЦБ\s*РФ|расч[её]тно-кассов|301\d{17}', line):
            continue
        if re.search(r'(?i)банк(?!овск)', line) and not re.search(r'(?i)БИК|ИНН|ОГРН|сч[её]т|р\s*/\s*с', line):
            if line.rstrip().endswith('-') and i + 1 < len(lines) and not re.search(r'\d', lines[i + 1]):
                line = line.rstrip() + lines[i + 1].strip()  # 30.11: «…г. Санкт-» + «Петербург»
            line = re.sub(r'(?i)^\s*(?:наименование\s+|название\s+)?банк\w*(?:[\s-]+получателя)?\s*:+\s*', '', line)
            # 1.12: фото таблицы — «‚: Наименование банка ФИЛИАЛ «ЕКАТЕРИНБУРГСКИЙ» + на следующей строке «АЛЬФА-БАНК»
            line = re.sub(r'(?i)^[^A-Za-zА-Яа-яЁё«"]*(?:наименование|название)\s+банк\w*\s*:?\s*', '', line)
            line = re.sub(r'«([^»«]*?)[:\s]+«', r'«\1» «', line)  # «ЕКАТЕРИНБУРГСКИЙ: «АЛЬФА-БАНК» — кавычку закрыть
            if line.count('«') > line.count('»') and i + 1 < len(lines) and not re.search(r'\d', lines[i + 1]):
                line = line.rstrip() + '» ' + lines[i + 1].strip(' |:')
                line = line.replace('»» ', '» ')
            out['bankName'] = ' '.join(line.split()).strip(' ,.:')[:160]
            break
    m = re.search(r'(?is)(?:юр\w*\.?\s*(?:и\s+\w+\s+)?адрес|юридический\s*адрес|адрес\s*регистрац\w*|'
                  r'адрес\s*(?:места\s*)?(?:нахождения|местонахождения)|место\s*нахождения)\s*:?\s*(.+?)'
                  r'(?=ИНН|ОГРН|КПП|БИК|ФИЛИАЛ|р\s*/\s*с|расч\w*|почт\w*\.?\s*адрес|фактич\w*|телефон|тел\b|тел\.|e-?mail|банк|$)', b)
    if m:
        addr = re.sub(r'^\([^)]*\)\s*', '', ' '.join(m.group(1).split()))  # «(указываем в счёт-фактуре…) 197350…»
        addr = re.sub(r'\s*,\s*', ', ', addr).strip(' ,.')
        addr = re.sub(r'\b(г|ул|д|лит|оф|пом|корп|стр|к)\.\s*', r'\1. ', addr)
        addr = re.sub(r'\s+', ' ', addr)
        out['legalAddress'] = addr[:300]
    out.update(_labeled(b))  # 9.12: строки таблицы карточки — главнее старого фирменного подвала («Карта партнёра» Метпром-Урала)
    return out


def _labeled(b):
    """9.12: «КПП: 667801001», «Расчетный счет: 407…», «БИК: 044…», «Кор. счет: 301…», «Реквизиты банка: АО "ТБанк"» —
    отдельные строки таблицы карточки. В подвале бланка бывают старые данные (другой КПП, прежний банк) — берём строки таблицы."""
    out = {}
    one = lambda pat: next(iter(re.findall(pat, b)), '')  # noqa: E731
    kpp = one(r'(?im)^\s*КПП\s*:\s*(\d{9})\s*$')
    rs = one(r'(?im)^\s*Р(?:асч[её]тный)?\s*сч[её]т\s*:\s*(40[5-8]\d{17})\s*$')
    bik = one(r'(?im)^\s*БИК\s*:\s*(04\d{7})\s*$')
    corr = one(r'(?im)^\s*Кор\w*\.?\s*сч[её]т\s*:\s*(301\d{17})\s*$')
    bank = one(r'(?im)^\s*(?:Реквизиты\s+банка|Банк|Наименование\s+банка)\s*:\s*(.{3,120}?)\s*$')
    if kpp:
        out['kpp'] = kpp
    if rs and bik:
        out['accountId'] = f'{rs}/{bik}'
    if corr:
        out['bankCorrAccount'] = corr
    if bank:
        out['bankName'] = bank.strip(' ,.:')
    return out


def missing(req, kind):
    """Чего не хватает для нормального счёта: [названия]. ИП без КПП — норма."""
    need = [('accountId', 'р/с и БИК'), ('legalAddress', 'юр. адрес')] + ([('kpp', 'КПП')] if kind == 'company' else [])
    return [name for key, name in need if not req.get(key)]


def company(text):
    """(ИНН, название) первого заказчика в карточке/договоре — не нас (ООО «Армада»)."""
    t = _join_digits(' '.join((text or '').split()))
    inn = next((x for x in re.findall(r'(?i)ИНН\D{0,12}?(\d{12}|\d{10})(?!\d)', t) if x != OUR_INN), '')
    card = re.search(r'(?i)карточк\w*\s+(?:предприят|организац|контрагент)|реквизит|наименование\s+банка|ОГРН', t)
    if not inn and card:
        # 1.12: фото таблицы-карточки — подпись «ИНН» потерялась, число на своей строке осталось («6685207237»)
        inn = next((ln.strip(' .:;|—-') for ln in _join_digits(text).splitlines()
                    if re.fullmatch(r'\d{10}|\d{12}', ln.strip(' .:;|—-')) and ln.strip(' .:;|—-') != OUR_INN
                    and not ln.strip(' .:;|—-').startswith(('79', '89'))), '')
    names = [re.split(r'\s+(?:Адрес|ИНН|ОГРН|КПП|Юр)', m)[0].strip(' ,.:')
             for m in re.findall(r'((?:ООО|ИП|АО|ПАО|ЗАО|ОАО)\s+[«"]?[^»"\n,;:]{2,60}[»"]?)', t)]
    full = re.search(r'(?i)обществ\w*\s+с\s+ограниченн\w*\s+ответственност\w*\s*[«"]([^»"]{2,60})[»"]', t)
    names = ([f'ООО «{full.group(1).strip()}»'] if full and not re.search(r'(?i)армада', full.group(1)) else []) + names
    m = re.search(r'Индивидуальн\w+\s+предпринимател\w+\s+([А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+){0,2})', t)
    names = ([f'ИП {m.group(1)}'] if m else []) + names
    short = re.search(r'(?im)^\s*Сокращ[её]нн\w+\s+наименование\s*:\s*((?:ООО|ИП|АО|ПАО|ЗАО|ОАО)\s+[^\n]{2,80}?)\s*$', _join_digits(text))
    names = ([short.group(1).strip(' ,.')] if short else []) + names  # 9.12: «Сокращенное наименование» карточки — первым
    names = [n for n in names if len(inn) == 12 or not n.upper().startswith('ИП ')]  # ИП — только при 12-значном ИНН (у ООО ИП — «управляющий»)
    bad = re.compile(r'(?i)армада|наименован|карточк|реквизит|сведени|банк')
    name = next((n for n in names if not bad.search(n) and len(n) > 4), '')
    return inn, name


def contacts(text):
    """Почта и почтовый адрес (куда слать оригиналы) из карточки: {'email', 'post_address'}."""
    t = ' '.join(_join_digits(text or '').split())
    out = {}
    m = re.search(r'(?i)тел\w*\.?\s*:?\s*(\+?[\d(][\d\s()\-]{8,18}\d)', t)
    if m:
        ph = ' '.join(m.group(1).split())
        if not _co.get('phone').replace(' ', '')[-7:] in ph.replace(' ', ''):
            out['phone'] = ph
    m = re.search(r'[\w.+-]+@[\w-]+\.[\w.-]+', t)
    if m and 'armada' not in m.group(0).lower():
        out['email'] = m.group(0).strip('.')
    # 1.12: и «Почтовый и фактический адрес», «Юр. и почтовый адрес»; свой адрес (Цветочная) в заявке — не заказчика
    from utils import company
    for m in re.finditer(r'(?i)почт\w*\.?\s*(?:и\s+фактич\w*\s+)?адрес\s*:?\s*(.+?)(?=ИНН|ОГРН|КПП|БИК|р\s*/\s*с|'
                         r'расч\w*|телефон|тел\b|тел\.|e-?mail|электрон|банк|курьер|ЭДО|заказчик|перевозчик|исполнител|'
                         r'фактич\w*\.?\s+адрес|адрес\s*:?\s*фактич\w*|'  # 10.12: и «Адрес фактический» (обратный порядок)
                         r'[\w.+-]+@|$)', t):
        addr = m.group(1).strip(' ,.:')[:300]
        if len(addr) >= 10 and company.get('address_mark').lower() not in addr.lower():
            out['post_address'] = addr
            break
    return out
