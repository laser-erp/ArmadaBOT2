"""Кнопки Telegram → кнопки MAX.
Встроенные (inline) → callback/link. Нижние (reply) — в MAX их нет: кнопка «message» шлёт боту тот же текст,
что прислал бы человек, нажав нижнюю кнопку в Telegram; «📱 контакт» и «📍 геопозиция» — свои типы кнопок MAX."""
import json

ROW = 7       # кнопок в ряду
ROW_LINK = 3  # кнопок-ссылок в ряду
ROWS = 30


def _markup(raw):
    if not raw:
        return {}
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except ValueError:
            return {}
    return raw if isinstance(raw, dict) else {}


def _inline(b):
    if b.get('url'):
        return {'type': 'link', 'text': b.get('text', '')[:128], 'url': b['url']}
    out = {'type': 'callback', 'text': b.get('text', '')[:128], 'payload': b.get('callback_data') or b.get('text', '')}
    if b.get('style') in ('success', 'danger'):  # 8.12: цвет кнопки — проба (utils/btn_style)
        out['intent'] = {'success': 'positive', 'danger': 'negative'}[b['style']]
    return out


def _reply(b):
    if isinstance(b, str):
        b = {'text': b}
    if b.get('request_contact'):
        return {'type': 'request_contact', 'text': b.get('text', '')[:128]}
    if b.get('request_location'):
        return {'type': 'request_geo_location', 'text': b.get('text', '')[:128]}
    return {'type': 'message', 'text': b.get('text', '')[:128]}


def _split(row):
    """Ряд длиннее разрешённого → несколько рядов."""
    size = ROW_LINK if any(b['type'] != 'callback' and b['type'] != 'message' for b in row) else ROW
    if len(row) > 2 and max(len(b.get('text', '')) for b in row) > 6:  # 7.12: в MAX длинные подписи в тесной строке
        size = 2                                                          # обрезаются («¼ (~2…») — по две в ряд
    return [row[i:i + size] for i in range(0, len(row), size)] or []


def buttons(raw):
    """reply_markup Telegram (строка JSON или dict) → список рядов кнопок MAX (может быть пустым)."""
    m = _markup(raw)
    if 'inline_keyboard' in m:
        rows = [[_inline(b) for b in row] for row in m['inline_keyboard']]
    elif 'keyboard' in m:
        rows = [[_reply(b) for b in row] for row in m['keyboard']]
    else:
        return []
    out = []
    for r in rows:
        out.extend(_split(r))
    return out[:ROWS]


def attachment(raw):
    """→ вложение MAX с клавиатурой или None."""
    rows = buttons(raw)
    return {'type': 'inline_keyboard', 'payload': {'buttons': rows}} if rows else None


def is_remove(raw):
    return bool(_markup(raw).get('remove_keyboard'))
