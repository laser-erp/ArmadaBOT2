"""После счёта/акта по заказу — сразу собрать пакет к отправке (Евгений 8.12: «заказ закрыт — значит выполнен; логично
продолжить: сформировать пакет»). Счёт по ЗАЯВКЕ (предоплата перед поездкой; заказчик известен из заявки) — как раньше,
только письмо заказчику. Счёт по ЗАКАЗУ (ключ 'tNN': заказчика указывают, когда заказ уже закрыт) — рейс выполнен → пакет."""
import logging


def order_tid(key):
    """Номер заказа, если счёт выставляется по заказу ('t22' → '22'); по заявке (другой ключ) — None."""
    key = str(key)
    return key[1:] if key.startswith('t') and key[1:].isdigit() else None


async def after_bill(message, key):
    try:
        tid = order_tid(key)
        if not tid:
            return
        await message.answer(f'Заказ №{tid} уже выполнен — собираю документы к отправке.')
        from handlers.admin.print_pack import send as pack  # одним файлом для печати: счёт, акт, заявка, конверт
        await pack(message, tid)
        from handlers.admin.pochta_letter import offer  # и заказное письмо Почтой России
        await offer(message, tid)
    except Exception:
        logging.exception('После счёта: пакет к отправке')
