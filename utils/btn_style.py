"""Цвет кнопок — проба (Евгений 8.12: «давай»). Telegram: поле style кнопки (primary — синяя, success — зелёная,
danger — красная); MAX: intent (positive / negative). Цвет — по начале callback_data из списка STYLE. Сначала только
несколько экранов; расширяем списком, если понравится."""
import json

STYLE = [
    ('bk_no', 'danger'),      # «Не нужно» в «Документы: счёт/акт»
    ('tkno_', 'danger'),      # «Не нужно» — трек заказчику
    ('upd_go', 'success'),    # «✅ Обновить» / «🔄 Обновить бота»
    ('tkq_', 'success'),      # «📧 Отправить трек заказчику»
    ('plh_', 'success'),      # «✅ Сдал на почте»
    ('zl_0_1', 'primary'),    # «❗ Требуют действий»
]
INTENT = {'success': 'positive', 'danger': 'negative'}


def style_of(callback_data):
    cb = str(callback_data or '')
    return next((s for p, s in STYLE if cb.startswith(p)), '')


def apply(markup):
    """reply_markup (JSON-строка или dict) → то же, у inline-кнопок из списка — style. Другое — без изменений."""
    try:
        m = json.loads(markup) if isinstance(markup, str) else markup
        if not isinstance(m, dict) or 'inline_keyboard' not in m:
            return markup
        for row in m['inline_keyboard']:
            for b in row:
                s = style_of(b.get('callback_data'))
                if s and 'style' not in b:
                    b['style'] = s
        return json.dumps(m, ensure_ascii=False) if isinstance(markup, str) else m
    except Exception:
        return markup


def strip(markup):
    """Убрать style у всех кнопок (запасной путь: Telegram не принял поле — шлём как раньше)."""
    try:
        m = json.loads(markup) if isinstance(markup, str) else markup
        for row in (m or {}).get('inline_keyboard', []):
            for b in row:
                b.pop('style', None)
        return json.dumps(m, ensure_ascii=False) if isinstance(markup, str) else m
    except Exception:
        return markup
