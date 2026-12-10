"""Заказ по заявке (Евгений 24.11): «На загрузке» → одометр → маршрут из заявки (у водителя не спрашиваем) →
заказ связан с заявкой, в строку заказа сразу заказчик и ставка из заявки."""
import datetime
import logging

from utils import zayavka_queue as zq
from utils import zayavka_store as store


def current_for(user_id):
    """(номер заявки, маршрут) — если у водителя есть заявка под этот заказ, иначе (None, None)."""
    zid, meta = zq.mine(user_id, datetime.datetime.now())
    route = zq.route(meta.get('fields', {})) if zid else ''
    return (zid, route) if route else (None, None)


async def link_order(zid, track_id):
    meta = store.save(zid, track_id=track_id)
    f = meta.get('fields', {})
    try:
        from gs.order_write import write_from_zayavka
        from utils.busy import run
        await run(write_from_zayavka, track_id, zq.customer_name(f), f.get('price'), f.get('nds'))
    except Exception:  # таблица не ответила — админ впишет при расчёте, как раньше
        logging.exception('Заявка %s: не записали заказчика/ставку в заказ %s', zid, track_id)


def load_text(f, notes=()):
    """Водителю при «Выехал» (Евгений 1.12): куда и когда на загрузку и кому звонить."""
    from utils.zayavka_driver import _when
    lines = ['🚛 Едем на загрузку:']
    if _when(f):
        lines.append(f'📅 {_when(f)}')
    lines.append(f'📍 Загрузка: {f.get("load") or "— уточните у диспетчера"}')
    if f.get('load_contact'):
        lines.append(f'📞 Контакт на загрузке: {f["load_contact"]}')
    if notes:
        lines += ['', '📝 Примечание:'] + [f'• {n}' for n in notes]
    return '\n'.join(lines)


def departed_info(user_id):
    """«🚛 Выехал» (Евгений 25.11: «у водителя должен появиться заказ, на который он едет»):
    (текст водителю, хвост для админа) по текущей заявке; заявки нет — ('', '')."""
    from utils.zayavka_driver import message as driver_message
    from utils.zayavka_remind import FMT, when_text
    zid, meta = zq.mine(user_id, datetime.datetime.now())
    if not zid:
        return '', ''
    if not meta.get('accepted_at'):  # выехал по заявке — значит принял, напоминания «подтвердите» не нужны
        store.save(zid, accepted_at=datetime.datetime.now().strftime(FMT))
    f = meta.get('fields', {})
    text = load_text(f, meta.get('extra', []))  # 1.12: при «Выехал» — загрузка и контакт; выгрузка — при «Загрузился»
    return text, f': {f.get("load") or "—"} (заявка на {when_text(f)})'
