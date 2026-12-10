"""Короткий маршрут для кнопок (Евгений 25.11: «читается не полностью, это не удобно»).

Кнопка Telegram на телефоне вмещает ~30 знаков. Убираем «г. Санкт-Петербург», «СПб», «ул.», «д.», скобки —
остаются улица и дом: «Волго-Донской 1 → Ольгинская дорога 3/20с1». Полный маршрут — в тексте сообщения.
"""
import re

CITY = re.compile(r'(?i)\b(г\.?\s*)?(санкт[\s-]*петербург|спб|ленинградская\s+обл\w*|ло)\b\.?,?|'
                  r'\b(г\.|город|ул\.|улица|д\.|дом|пр-т|пр\.|проспект|корп\.)\s*')
ARROWS = re.compile(r'\s*(?:→|->|—|–|\s-\s)\s*')


def _part(text):
    text = re.sub(r'\([^)]*\)', '', text or '')
    text = CITY.sub(' ', text)
    text = re.sub(r'[\s,]+', ' ', text).strip(' ,.-')
    return text


GENERIC = {'дорога', 'шоссе', 'набережная', 'наб', 'переулок', 'пер', 'бульвар', 'площадь', 'пл', 'линия', 'проезд'}


def _brief(part):
    """«Волго-Донской 1», «Ольгинская 3/20с1», «9-го Января», «Московский 65»."""
    words = [w for w in part.split() if w.lower().strip('.') not in GENERIC]
    if not words:
        return part
    k = 2 if re.search(r'\d', words[0]) and len(words) > 1 else 1
    name = ' '.join(words[:k])
    num = next((w for w in words[k:] if re.search(r'\d', w)), '')
    if not num and len(words) > k:  # без номера дома — два слова («Деловые линии»)
        name = ' '.join(words[:k + 1])
    return f'{name} {num}'.strip()


def short(route, limit=36):
    parts = [p for p in (_part(x) for x in ARROWS.split(route or '')) if p]
    text = ' → '.join(parts) if parts else (route or '—')
    if len(text) > limit:
        text = ' → '.join(_brief(p) for p in parts)
    return text if len(text) <= limit else text[:limit - 1] + '…'
