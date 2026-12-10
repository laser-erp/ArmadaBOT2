"""Письмо «Документы по заказу» — по образцу Евгения 26.11 («Вот так хочу чтобы было»):
Тема: Документы по заказу №… от …
Добрый день! Направляем закрывающие документы по заказу №… (маршрут: А → Б, дата перевозки …):
  📎 Счёт №… от … — … ₽ / 📎 Акт / УПД №… от … / 📎 Транспортная накладная (ЭТрН) №…
Оплата — по реквизитам в счёте, срок — до ….
Оригиналы с подписью и печатью — по ЭДО или почтой, как вам удобнее. Просим подтвердить получение ответным письмом.
Номер заказа — номер договора-заявки заказчика (по нему он ищет у себя), нет — наш номер заказа."""
import datetime


def _ru(iso_or_ru):
    s = str(iso_or_ru or '').strip()
    if len(s) >= 10 and s[4] == '-':
        return f'{s[8:10]}.{s[5:7]}.{s[:4]}'
    return s


def _rub(x):
    return f'{float(x or 0):,.0f}'.replace(',', ' ')


def build(info, doc, scans=0, ttn_no=''):
    """info — bank_docs.gather(key), doc — запись документа. → (тема, вступление, [строки вложений], окончание)."""
    from utils.route_short import short
    number = info.get('number') if info.get('number') and info.get('number') != 'Б/Н' else ''
    order = f'№{number}' + (f' от {info["number_date"]}' if info.get('number_date') else '') if number \
        else (f'№{info["track_id"]}' if info.get('track_id') else '')
    trip = info.get('unload_date') or info.get('load_date') or ''
    subject = f'Документы по заказу {order}'.strip() if order else f'Документы по перевозке {trip}'.strip()
    route = short(info.get('route') or '', 80) if info.get('route') else ''
    about = ', '.join(x for x in (f'маршрут: {route}' if route else '', f'дата перевозки {trip}' if trip else '') if x)
    intro = 'Добрый день!\n\nНаправляем закрывающие документы' + (f' по заказу {order}' if order else '') + \
        (f' ({about})' if about else '') + ':'
    date = _ru(doc.get('doc_date')) or datetime.date.today().strftime('%d.%m.%Y')
    items = []
    if doc.get('bill'):
        items.append(f'Счёт №{doc.get("bill_no", "")} от {date} — {_rub(doc.get("amount"))} ₽')
    if doc.get('act'):
        items.append(f'Акт / УПД №{doc.get("bill_no", "")} от {date}')
    if scans:
        items.append('Транспортная накладная (ЭТрН)' + (f' №{ttn_no}' if ttn_no else '') +
                     (f' — {scans} стр.' if scans > 1 else ''))
    due = _ru(doc.get('due'))
    outro = 'Оплата — по реквизитам в счёте' + (f', срок — до {due}.' if due else '.') + \
        '\n\nОригиналы с подписью и печатью — по ЭДО или почтой, как вам удобнее. ' \
        'Просим подтвердить получение ответным письмом.'
    return subject, intro, items, outro


def plain(intro, items, outro):
    return intro + '\n' + ''.join(f'\n  📎 {x}' for x in items) + '\n\n' + outro
