"""Чек Почты России → трек, получатель, дата, стоимость (Евгений 26.11: «А если я боту буду присылать чеки?» → «Делать»).
Текст — из распознавания фото (utils/zayavka_read). Не чек почты — None (дальше как заявка/карточка).
Образцы чеков 25.11: «1 РПО № 19435556025852», «Адресат: ООО АТП - 15 ЛОГИСТИКА», «ИТОГ =143.60», «25.11.26 19:55»;
бывает без «Адресат» — получатель строкой над «РПО» («ООО Альтернативные линии Северо-Запад»)."""
import datetime
import re


def is_receipt(text):
    """30.11: заявку Мирончука («Почтовый адрес», «коРПОрация») бот принял за чек — теперь нужны оба признака
    целыми словами: почта («Почта России», «Отделение Почты», ИНН Почты, «ОПС 194355») и чек («РПО», касса, квитанция)."""
    t = (text or '').lower()
    post = re.search(r'почта\s+росси|отделение\s+почт|7724490000|\bопс\s*\d', t)
    check = re.search(r'\bрпо\b|\bкасс|квитанц|пересылк|письмо\s+заказн', t)
    return bool(post and check)


def _track(text):
    m = re.search(r'(?i)(?:рпо|р\s*п\s*о|pno|рп0|\bро)\D{0,8}(\d[\d ]{12,16}\d)', text)
    if m:
        digits = re.sub(r'\D', '', m.group(1))
        if len(digits) == 14:
            return digits
    m = re.search(r'(?<!\d)([18]\d{13})(?!\d)', text)  # трек Почты — 14 цифр (обычно на 1… или 8…)
    return m.group(1) if m else ''


def _date(text):
    found = re.findall(r'(\d{2})[.,](\d{2})[.,](\d{2,4})\s+\d{1,2}[:.]\d{2}', text)
    for d, mth, y in reversed(found):
        year = int(y) + 2000 if len(y) == 2 else int(y)
        try:
            return datetime.date(year, int(mth), int(d))
        except ValueError:
            continue
    return None


def _cost(text):
    m = re.search(r'(?i)итог\W{0,6}(\d{1,6}[.,]\d{2})', text)
    if m:
        return float(m.group(1).replace(',', '.'))
    # 26.11: на фото «ИТОГ» часто не читается — берём самую большую сумму «=148.60» / «“131.40» (до 3 000 ₽)
    sums = [float(x.replace(',', '.')) for x in re.findall(r'[=“"«]\s*(\d{1,4}[.,]\d{2})(?!\d)', text)]
    sums = [x for x in sums if 0 < x < 3000]
    return max(sums) if sums else None


SKIP = r'(?i)отделен|смартфон|почт|касс|квитанц|письмо|отправит|армада|нас |ндс|чек'


def _to(text):
    # 1.12: «йлресат: АТИ РАКЕТА» (распознавание испортило «Адресат»), а «Адрес адресата: 191002…» — это адрес, не имя
    for line in text.splitlines():
        m = re.match(r'(?i)^\W*[а-яёa-z]{0,3}ресат\s*[:;]\s*(.+)', line.strip())
        if m and m.group(1).strip() and not re.search(r'(?i)адрес\w*\s+\w*ресат', line):
            return _tidy(m.group(1))
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    for i, line in enumerate(lines):  # строка после «Отправитель: ООО АРМАДА» — получатель
        if re.search(r'(?i)отправител', line) and i + 1 < len(lines) and not re.search(SKIP, lines[i + 1]):
            return _tidy(lines[i + 1])
    for i, line in enumerate(lines):  # строка над «РПО №»
        if re.search(r'(?i)рпо|р\s*о\s+\d', line) and i and not re.search(SKIP, lines[i - 1]):
            return _tidy(lines[i - 1])
    for i, line in enumerate(lines):  # первая осмысленная строка после «Кассовый чек»
        if re.search(r'(?i)кассов', line):
            for nxt in lines[i + 1:i + 4]:
                if not re.search(SKIP, nxt) and len(re.findall(r'[А-Яа-яЁё]', nxt)) >= 5:
                    return _tidy(re.sub(r'^[A-Za-z]{1,3}\s+', '', nxt))
    return ''


def _tidy(name):
    name = re.sub(r'^0{3}(?=\s)', 'ООО', name.strip(' .,:;'))  # «000 Альтернативные…» → «ООО …»
    name = re.sub(r'\s*-\s*', '-', name)
    return re.sub(r'\s+', ' ', name)[:80]


def parse(text):
    """{'track', 'to', 'date' (date|None), 'cost' (float|None)} или None — не чек Почты России."""
    if not is_receipt(text):
        return None
    out = {'track': _track(text), 'to': _to(text), 'date': _date(text), 'cost': _cost(text)}
    m = re.search(r'(?i)\w*рес\w*\s+\w*ресат\w*\s*[:;]?\s*(\d{6})', text)  # индекс адреса получателя (191002)
    if m:
        out['index'] = m.group(1)
    return out  # чего не разобрал — бот спросит (трек, дата)


def _dist1(a, b):
    """Слова отличаются не больше чем одной буквой (распознавание путает Л/П, Ч/У)."""
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) <= 1
    if len(a) > len(b):
        a, b = b, a
    return any(b[:i] + b[i + 1:] == a for i in range(len(b)))


def norm(x):
    """Название без ООО/ИП, кавычек и регистра — как gs.customers.norm, без подключения к таблице.
    16.12: убираем и полные формы («общество с ограниченной ответственностью», «индивидуальный предприниматель»)."""
    x = re.sub(r'[«»"\'()]', ' ', str(x or '').lower().replace('ё', 'е'))
    x = re.sub(r'(?:публичное |закрытое |открытое )?(?:акционерное общество|общество с ограниченной ответственностью)'
               r'|индивидуальный предприниматель', ' ', x)
    return ' '.join(re.sub(r'\b(ооо|оао|зао|пао|ао|ип|тк|гк)\b', ' ', x).split())


def same_customer(receipt_to, name):
    """Получатель с чека похож на заказчика из календаря (по словам, с одной ошибкой распознавания)."""
    w1 = [w for w in norm(receipt_to).split() if len(w) >= 4]
    w2 = [w for w in norm(name).split() if len(w) >= 4]
    return any(_dist1(a, b) for a in w1 for b in w2)
