"""З/П водителя считает бот, когда админ вводит ставку (Евгений 18.11).

Процент (или фиксированная сумма) — лист «Настройки 2022»: строка водителя (столбец A),
столбец «З/П <цифры госномера>», например «З/П 277». Меньше 1 — доля от ставки, иначе — сумма за заказ.
З/П пишется в столбец I, начисляется на баланс, заказ получает статус payment.
"""
import logging
import re

import sqlalchemy as sa

from models.tables import Tracking
from gs.gs import _book, find_id
from utils.db_query import get_all_tracks_by_id, get_rider_by_user_id, update_balance, update_tracking_status
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid


def _num(value):
    s = str(value or '').replace('\xa0', '').replace(' ', '').replace('₽', '').replace(',', '.')
    try:
        return float(s)
    except ValueError:
        return None


def driver_rate(name, car_number):
    rows = sheet_ws(_book(), 'Настройки 2022').get('A1:F40')
    digits = re.search(r'\d{3}', car_number or '')
    if not rows or not digits:
        return None
    col = next((i for i, h in enumerate(rows[0]) if digits.group(0) in str(h)), None)
    if col is None:
        return None
    for r in rows[1:]:
        if r and r[0].strip() == (name or '').strip():
            return _num(r[col]) if col < len(r) else None
    return None


async def apply_salary(db, bot, track_id, amount_text):
    """Посчитать и начислить З/П по заказу. Возвращает текст для админа."""
    track = await get_all_tracks_by_id(db, int(track_id))
    rider = await get_rider_by_user_id(db, track.user_id)
    amount = _num(amount_text)
    from utils.busy import run  # 19.11: таблица — в отдельном потоке, бот не замирает
    ws = await run(lambda: sheet_main(_book()))
    row = await run(find_id, str(track_id))
    car = await run(lambda: ws.cell(row, 4).value)
    rate = await run(driver_rate, rider.username, car)
    if amount is None or rate is None:
        return f'З/П не посчитана: нет процента водителя {rider.username} для машины {car} в «Настройки 2022».'
    salary = int(round(amount * rate)) if rate < 1 else int(rate)
    old = track.salary or 0
    # сначала статус — чтобы проверка оплат (scheduler) не начислила второй раз
    await update_tracking_status(db, int(track_id), 'payment')
    await db.execute(sa.update(Tracking).where(Tracking.id == int(track_id)).values(salary=salary))
    await db.commit()
    await update_balance(db, rider.user_id, (rider.balance or 0) + salary - old)
    await run(ws.update, f'I{row}', salary)
    menu = None
    try:  # 9.12 (Евгений: «почему кнопки «Выехал»/«Закрыть смену» не под последним сообщением?»): сообщение об оплате приходит
        from utils.service import choose_menu  # позже остальных — действия водителя (меню) должны быть под ним
        menu = await choose_menu(rider.user_id, db)
    except Exception:
        logging.exception('Меню водителя под сообщением об оплате')
    try:
        if old:  # 7.12: в оба мессенджера — RoutingBot (maxbot/both.mirror)
            await bot.send_message(rider.user_id, f'З/П за заказ №{track_id} пересчитана: {salary} ₽ (было {old} ₽).', reply_markup=menu)
        else:
            await bot.send_message(rider.user_id, f'Начислена оплата за заказ №{track_id} по маршруту {track.track}: {salary} ₽',
                                   reply_markup=menu)
    except Exception:
        logging.exception('Не отправили водителю сообщение о З/П')
    return f'З/П водителя {rider.username}: {salary} ₽ — начислена.'
