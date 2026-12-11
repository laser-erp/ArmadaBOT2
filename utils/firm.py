"""Адрес почты → название фирмы (Евгений 7.12: «не адреса, а названия фирм»).

11.12: на кнопках «кому отправить» вылезали «=?utf-8?b?…?=» (неразобранный заголовок письма) и полные
названия вида «Индивидуальный предприниматель Мирончук Константин Олегович» — разбираем и сокращаем."""
import re
from email.header import decode_header

from utils import bank_store

EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')


def firm_of(address):
    """Адрес почты → название фирмы из заказчиков бота (Евгений 7.12: «не адреса, а названия фирм»); нет — адрес."""
    a = str(address).lower()
    try:
        for c in bank_store.load('clients').values():
            mails = [x.lower() for x in EMAIL.findall(str(c.get('email') or ''))]
            if a in mails and c.get('name'):
                return re.sub(r'\s+', ' ', str(c['name'])).strip()[:40]
    except Exception:
        pass
    return address


def clean(text):
    """Заголовок письма → читаемый текст: «=?utf-8?b?0JzQuNGA…?=» разбираем, пробелы выравниваем."""
    try:
        parts = decode_header(str(text or ''))
    except Exception:
        return ' '.join(str(text or '').split())
    out = []
    for chunk, enc in parts:
        if isinstance(chunk, bytes):
            try:
                chunk = chunk.decode(enc or 'utf-8', 'replace')
            except LookupError:
                chunk = chunk.decode('utf-8', 'replace')
        out.append(chunk)
    return ' '.join(''.join(out).split())


def short_firm(name, limit=32):
    """«Индивидуальный предприниматель Мирончук Константин Олегович» → «ИП Мирончук К.О.» (кнопки в чате узкие)."""
    from utils.org_short import short as org_short
    s = org_short(clean(name))
    if s.startswith('ИП '):
        w = s.split()
        if len(w) >= 4:  # ИП Фамилия Имя Отчество → ИП Фамилия И.О.
            s = f'{w[0]} {w[1]} ' + '.'.join(x[:1] for x in w[2:4]) + '.'
    return s[:limit]


GENERIC = ('ООО', 'ИП', 'АО', 'ПАО', 'ЗАО', 'ОАО', 'ОДО', 'АНО')


def label(name, address):
    """Подпись кнопки: название фирмы, а если в карточке только «ООО»/«ИП» без имени — адрес почты
    (11.12: в списке «кому отправить» была кнопка «ООО» — без названия)."""
    s = short_firm(name)
    return s if s and s not in GENERIC else str(address or '')
