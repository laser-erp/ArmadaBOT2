"""Сообщение водителю по заявке — без цены (Евгений 24.11).

Основные данные: дата и время, адрес загрузки, контакт на загрузке, адрес выгрузки, контакт на выгрузке.
Ниже — «Примечание»: что напишет админ. Цена, заказчик, оплата и реквизиты водителю не уходят.
"""


def _when(fields):
    d = fields.get('date')
    d = d.strftime('%d.%m.%Y') if hasattr(d, 'strftime') else (d or '')
    return ' '.join(x for x in (d, fields.get('time', '')) if x)


def message(fields, notes=(), preview=False):
    """preview=True — для админа: пустые пункты помечены «нет в заявке»."""
    miss = '— нет в заявке, допишите в примечание' if preview else ''
    lines = [f'📋 Заказ\n📅 Дата и время: {_when(fields) or miss}'.rstrip(': ')]
    from utils.zayavka_points import addresses
    for title, key, singular in (('📍 Загрузка', 'loadPoints', 'load'), ('🏁 Выгрузка', 'unloadPoints', 'unload')):
        items = addresses(fields, key, singular)
        if len(items) > 1:
            lines += [f'{title} {i}: {a}' for i, a in enumerate(items, 1)]
        elif fields.get(singular) or items or preview:
            lines.append(f'{title}: {items[0] if items else miss}')
    for title, key in (('📞 Контакт на загрузке', 'load_contact'), ('📞 Контакт на выгрузке', 'unload_contact')):
        if fields.get(key) or preview:
            lines.append(f'{title}: {fields.get(key) or miss}')
    if notes:
        lines.append('\n📝 Примечание:')
        lines += [f'• {n}' for n in notes]
    return '\n'.join(lines)
