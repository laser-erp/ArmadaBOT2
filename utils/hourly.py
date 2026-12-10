"""Почасовая ставка в заявке (Евгений 7.12: «в заказе указано 4+2 по 1200 — бот должен такие формулировки понимать;
это 4 часа работы и 2 часа подачи»). Заявка Мирончука: «1 200р. без НДС (4+2)». Минимум = (4 + 2) × 1 200 = 7 200;
работали дольше — (часы работы + 2 подачи) × 1 200."""
import re

PATTERNS = (
    # «1 200р. без НДС (4+2)», «1200 руб/час (4+1)»
    r'(\d[\d  ]{0,6})\s*(?:р\.?|руб\w*\.?|₽)[^()\n]{0,25}\(\s*(\d{1,2})\s*\+\s*(\d{1,2})\s*\)',
    # «4+2 по 1200», «(4+2) по 1 200 р.»
    r'\(?\s*(\d{1,2})\s*\+\s*(\d{1,2})\s*\)?\s*(?:ч\w*\.?\s*)?(?:по|x|х|×|\*)\s*(\d[\d  ]{0,6})',
)


def parse(text):
    """→ {'rate', 'work', 'feed'} или None."""
    t = ' '.join((text or '').split())
    m = re.search(PATTERNS[0], t, re.I)
    if m:
        rate, work, feed = m.group(1), m.group(2), m.group(3)
    else:
        m = re.search(PATTERNS[1], t, re.I)
        if not m:
            return None
        work, feed, rate = m.group(1), m.group(2), m.group(3)
    rate = int(re.sub(r'\D', '', rate))
    if not (100 <= rate <= 10000):  # ставка за час, не сумма рейса
        return None
    return {'rate': rate, 'work': int(work), 'feed': int(feed)}


def total(h, hours=None):
    """Сумма: часы работы (не меньше минимума) + подача, × ставка."""
    work = max(float(hours), h['work']) if hours is not None else h['work']
    return int(round((work + h['feed']) * h['rate']))


def label(h):
    return f'{h["work"]}+{h["feed"]} ч × {h["rate"]:,} ₽'.replace(',', ' ')
