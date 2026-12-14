"""Карточка предприятия и договор от заказчика (Евгений 25.11: «на почту приходит отдельно карточка предприятия,
вместе с заявкой и договором»). Админ пересылает боту все файлы письма; не заявка (нет адресов загрузки/выгрузки),
но есть ИНН и реквизиты — записываем реквизиты заказчика по ИНН, они пойдут в счёт и акт."""
import re

from utils import bank_store, requisites

NAMES = {'kpp': 'КПП', 'ogrn': 'ОГРН', 'accountId': 'р/с и БИК', 'bankCorrAccount': 'к/с', 'bankName': 'банк', 'legalAddress': 'юр. адрес'}


async def try_card(message, text, fields, sender=''):
    """True — это карточка/договор, реквизиты записаны (заявку не создаём)."""
    if fields.get('load') or fields.get('unload'):
        return False
    if re.search(r'(?i)сч[её]т\s+на\s+оплату|сч[её]т\s+№\s*\d+\s+от|акт\s+№\s*\d+\s+от', text):
        return False  # 26.11: наш счёт/акт (в нём наши и банка реквизиты) — не карточка заказчика
    from utils.shop_receipt import is_shop_receipt
    if is_shop_receipt(text):
        return False  # 2.12: кассовый чек магазина (ИНН магазина, «ПАО СБЕРБАНК») — не карточка заказчика
    inn, name = requisites.company(text)
    req = requisites.parse(text, inn) if inn else {}
    if not inn or not req:
        return False
    kind = 'Договор' if re.search(r'(?i)предмет\s+договора|договор\s+№|договор\s+(?:на|об?)\s', text) else 'Карточка'
    old = bank_store.client(inn)
    extra = requisites.contacts(text)  # 25.11: почта и почтовый адрес для оригиналов (у Лунева — в карточке)
    if sender:  # 30.11 (Евгений): почта заказчика — та, с которой пришло письмо, а не из текста карточки
        extra['email'] = sender
        old = {k: v for k, v in old.items() if k != 'email'}
    old_name = old.get('name')
    if old_name and len(inn) == 10 and re.match(r'(?i)ип\s', old_name):  # 9.12: у ООО записано «ИП <управляющий>» — исправить
        old_name = ''
    # 10.12: сохранённый адрес не затираем, но склейку («… к. 1 Фактический адрес: …») — заменяем чистым
    upd = requisites.merge_contacts(old, extra)
    bank_store.save_client(inn, name=old_name or name,  # 26.11: имя уже известного не меняем
                           req={**old.get('req', {}), **req}, **upd)
    if name:
        names = bank_store.load('names')
        names[name.lower()] = inn
        bank_store.save('names', names)
    got = ', '.join(NAMES[k] for k in NAMES if req.get(k))
    lack = requisites.missing(req, 'ip' if len(inn) == 12 else 'company')
    more = ''.join([f'\nПочта для документов: {extra["email"]}' if extra.get('email') else '',
                    f'\nТелефон: {extra["phone"]}' if extra.get('phone') else '',
                    f'\nОригиналы — по адресу: {extra["post_address"]}' if extra.get('post_address') else ''])
    await message.answer(f'🏢 {kind}: {name or "заказчик"} (ИНН {inn}) — записал реквизиты: {got}.'
                         + (f'\nНе нашёл: {", ".join(lack)}.' if lack else '') + more + '\nОни пойдут в счёт и акт.')
    try:  # 9.12: заказ этого заказчика ждёт счёта — сразу предложить «Счёт / Акт / Счёт и акт»
        from handlers.admin.bank_pick import pending_zid
        zid = pending_zid(inn)
        if zid:
            from handlers.admin.bank_docs import menu
            await menu(message, zid, head='✅ Реквизиты записаны — можно выставлять.\n\n')
    except Exception:
        import logging
        logging.exception('Карточка записана, меню счёта не показали')
    return True
