"""Карточка «Адреса заказа» для кругорейса: все точки маршрута по порядку (Евгений 24.12).

«Нажал адреса — а там не пишет весь маршрут»: для кругорейса (>2 точек) показываем каждую точку
с её контактом, а не только первую загрузку/выгрузку из заявки."""


def _contact(f, kind):
    return (f.get('load_contact') if kind == 'load' else f.get('unload_contact')) or ''


def card_text(f, points):
    """Текст карточки: дата/время заявки + все точки по порядку с контактами."""
    from utils.zayavka_driver import _when
    f = f or {}
    lines = ['📋 Заказ:']
    when = _when(f)
    if when:
        lines.append(f'📅 {when}')
    for i, p in enumerate(points or [], 1):
        kind = p.get('kind')
        mark = '📍 Загрузка' if kind == 'load' else '🏁 Выгрузка'
        lines.append(f'{i}. {mark}: {p.get("address") or "—"}')
        c = _contact(f, kind)
        if c:
            lines.append(f'📞 Контакт на {"загрузке" if kind == "load" else "выгрузке"}: {c}')
    return '\n'.join(lines)


def loaded_text(f, point):
    """Сообщение после «Загрузился» для кругорейса: следующая точка (выгрузка или загрузка) и её контакт."""
    f = f or {}
    kind = (point or {}).get('kind')
    if kind == 'unload':
        lines = ['📦 Загрузились — едем на выгрузку:', f'🏁 Выгрузка: {point.get("address") or "—"}']
        c = _contact(f, 'unload')
        if c:
            lines.append(f'📞 Контакт на выгрузке: {c}')
        return '\n'.join(lines) + '\nКогда приедете на выгрузку — нажмите «🚚 Прибыл на выгрузку».'
    lines = ['📦 Загрузились — дальше загрузка:', f'📍 Загрузка: {point.get("address") or "—"}']
    c = _contact(f, 'load')
    if c:
        lines.append(f'📞 Контакт на загрузке: {c}')
    return '\n'.join(lines) + '\nКогда загрузитесь — нажмите «📦 Загрузился».'
