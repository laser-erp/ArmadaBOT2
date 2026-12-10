"""Сообщение водителю по заявке — без цены (Евгений 24.11).

Основные данные: дата и время, адрес загрузки, контакт на загрузке, адрес выгрузки, контакт на выгрузке.
Ниже — «Примечание»: что напишет админ. Цена, заказчик, оплата и реквизиты водителю не уходят.
"""
ROWS = (('📍 Загрузка', 'load'), ('📞 Контакт на загрузке', 'load_contact'),
        ('🏁 Выгрузка', 'unload'), ('📞 Контакт на выгрузке', 'unload_contact'))


def _when(fields):
    d = fields.get('date')
    d = d.strftime('%d.%m.%Y') if hasattr(d, 'strftime') else (d or '')
    return ' '.join(x for x in (d, fields.get('time', '')) if x)


def message(fields, notes=(), preview=False):
    """preview=True — для админа: пустые пункты помечены «нет в заявке»."""
    miss = '— нет в заявке, допишите в примечание' if preview else ''
    lines = [f'📋 Заказ\n📅 Дата и время: {_when(fields) or miss}'.rstrip(': ')]
    for title, key in ROWS:
        if fields.get(key) or preview:
            lines.append(f'{title}: {fields.get(key) or miss}')
    if notes:
        lines.append('\n📝 Примечание:')
        lines += [f'• {n}' for n in notes]
    return '\n'.join(lines)
