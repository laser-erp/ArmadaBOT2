"""Адрес почты → название фирмы (Евгений 7.12: «не адреса, а названия фирм»)."""
import re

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
