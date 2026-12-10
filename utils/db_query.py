import datetime
import logging
from datetime import date, timedelta

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError, DBAPIError
from sqlalchemy.future import select
from sqlalchemy.orm.session import sessionmaker

from models.tables import Rider, Car, Tracking, Message, Shift


async def get_users(session: AsyncSession):
    """Возвращает всех пользователей"""
    users = await session.execute(sa.select(Rider).order_by(Rider.user_id))
    return users.scalars().all()


async def add_rider(session: AsyncSession, user_id: int, username: str) :
    """
        Добавляет нового пользователя
        :param session:
        :param user_id:
        :param subscribe: Количество дней, на сколько активируется подписка у человека
        :return: bool
    """

    user = Rider(user_id=int(user_id), username=username, balance=0)
    session.add(user)

    try:
        await session.commit()
        return True
    except (IntegrityError, DBAPIError):
        print('Ошибка при добавлении водителя')
        await session.rollback()
        return False


async def delete_rider(session: AsyncSession, user_id: int):
    user_id = int(user_id)
    await session.execute(sa.delete(Rider).where(Rider.user_id == user_id).returning("*"))
    try:
        await session.commit()
        return True
    except (IntegrityError, DBAPIError):
        print('Ошибка при добавлении водителя')
        await session.rollback()
        return False


async def add_car(session: AsyncSession, number: str):
    """Добавить машину → (True, '') или (False, причина). 30.11 (журнал бота): в базе нет счётчика «id» у машин
    (relation "id" does not exist) — id = max(id)+1 ставим сами; ошибка — в журнал и причина админу."""
    import logging
    exists = (await session.execute(sa.select(Car).where(Car.number == number))).scalars().first()
    if exists:
        return False, 'такая машина уже есть'
    try:
        next_id = (await session.execute(sa.select(sa.func.coalesce(sa.func.max(Car.id), 0) + 1))).scalar()
        session.add(Car(id=next_id, number=number, consumption=None, mileage=None))
        await session.commit()
        return True, ''
    except (IntegrityError, DBAPIError) as e:
        await session.rollback()
        logging.exception('Машина %s: не добавили', number)
        return False, str(getattr(e, 'orig', e))[:200]


async def get_all_car(session: AsyncSession):
    cars = await session.execute(sa.select(Car))
    return cars.scalars().all()

async def update_cars_status_sh(session_factory: sessionmaker, id: int, status: bool):
    async with session_factory() as session:
        car = await session.execute(sa.update(Car).where(Car.id == id).values(eto=status))
        await session.commit()

async def update_cars_status(session: AsyncSession, id: int, status: bool):
    car = await session.execute(sa.update(Car).where(Car.id == id).values(eto=status))
    await session.commit()


async def get_all_car_session(session_factory: sessionmaker) :
    async with session_factory() as session:
        cars = await session.execute(sa.select(Car))
    return cars.scalars().all()

async def get_car_by_id(session: AsyncSession, id: int):
    car = await session.execute(sa.select(Car).where(Car.id == id))
    return car.scalars().all()[0]


async def add_track(session: AsyncSession, args):
    track = Tracking(user_id=args['user_id'], time=args['time'], track=args['track'], status='active', mileage=args['mileage'], time_end=args['dt_time'])
    session.add(track)
    # try:
    await session.commit()

    return True, track.id
    # except (IntegrityError, DBAPIError):
    #     print('Ошибка при добавлении заказа')
    #     await session.rollback()
    #     return False


async def add_message(session: AsyncSession, user_id, text):
    user = Message(user_id=int(user_id), text=text, status='active')
    session.add(user)

    try:
        await session.commit()
        return True
    except (IntegrityError, DBAPIError):
        print('Ошибка при добавлении водителя')
        await session.rollback()
        return False

async def get_message(session_factory: sessionmaker) :
    async with session_factory() as session:
        message = await session.execute(sa.select(Message).where(Message.status == 'active'))
    return message.scalars().all()



async def get_message_by_id(session: AsyncSession, id: int):
    message = await session.execute(sa.select(Message).where(Message.id == id))
    return message.scalars().all()[0]


async def update_message_status(session_factory: sessionmaker, id: int):
    async with session_factory() as session:
        message = await session.execute(sa.update(Message).where(Message.id == id).values(status='inactive'))
        await session.commit()


async def update_tracking_status(session: AsyncSession, id: int, status: str):
    tracking = await session.execute(sa.update(Tracking).where(Tracking.id == id).values(status=status))
    await session.commit()


async def update_tracking_status_sh(session_factory: sessionmaker, id: int, status: str):
    async with session_factory() as session:
        tracking = await session.execute(sa.update(Tracking).where(Tracking.id == id).values(status=status))
        await session.commit()


async def get_rider_by_user_id(session: AsyncSession, user_id: int):
    rider = await session.execute(sa.select(Rider).where(Rider.user_id == user_id))
    result = rider.scalars().all()
    if not result:
        return None
    return result[0]

async def del_track(session: AsyncSession, id: int):
    await session.execute(sa.delete(Tracking).where(Tracking.id == id))
    await session.commit()

async def get_rider_by_user_id_sh(session_factory: sessionmaker, user_id: int) -> Rider:
    async with session_factory() as session:
        rider = await session.execute(sa.select(Rider).where(Rider.user_id == user_id))
        result = rider.scalars().all()
    if not result:
        return None
    return result[0]


async def get_all_tracks_by_user_id(session: AsyncSession, user_id: int):
    tracks = await session.execute(sa.select(Tracking).where(Tracking.user_id == user_id))
    return tracks.scalars().all()

async def get_all_tracks(session: AsyncSession):
    tracks = await session.execute(sa.select(Tracking))
    return tracks.scalars().all()


async def get_all_tracks_by_status_id(session: AsyncSession, status: str):
    tracks = await session.execute(sa.select(Tracking).where(Tracking.status == status))
    return tracks.scalars().all()

async def get_all_tracks_by_id(session: AsyncSession, id: int):
    tracks = await session.execute(sa.select(Tracking).where(Tracking.id == id))
    return tracks.scalars().all()[0]


async def update_balance_sh(session_factory: sessionmaker, user_id: int, balance: int):
    async with session_factory() as session:
        rider = await session.execute(sa.update(Rider).where(Rider.user_id == user_id).values(balance=balance))
        await session.commit()

async def update_salary(session_factory: sessionmaker, track_id: int, salary: int):
    async with session_factory() as session:
        track = await session.execute(sa.update(Tracking).where(Tracking.id == track_id).values(salary=salary))
        await session.commit()


async def get_all_tracks_by_status_id_sh(session_factory: sessionmaker, status):
    async with session_factory() as session:
        tracks = await session.execute(sa.select(Tracking).where(Tracking.status == status))
        return tracks.scalars().all()


async def update_balance(session: AsyncSession, user_id: int, balance: int):
    rider = await session.execute(sa.update(Rider).where(Rider.user_id == user_id).values(balance=balance))
    await session.commit()

async def update_status(session: AsyncSession, user_id: int, status: bool):
    rider = await session.execute(sa.update(Rider).where(Rider.user_id == user_id).values(status=status))
    await session.commit()


async def update_mileage(session: AsyncSession, id, text):
    track = await session.execute(sa.update(Tracking).where(Tracking.id == id).values(mileage=text))
    await session.commit()

async def add_shift(session: AsyncSession, user_id: int):
    user = Shift(user_id=int(user_id), start_time = '22')
    session.add(user)
    try:
        await session.commit()
        return True
    except (IntegrityError, DBAPIError):
        print('Ошибка при добавлении водителя')
        await session.rollback()
        return False

async def get_all_rider(session_factory: sessionmaker):
    async with session_factory() as session:
        rider = await session.execute(sa.select(Rider))
    return rider.scalars().all()

async def update_track_by_marshrut(session: AsyncSession, id: int, name: str):
    track = await session.execute(sa.update(Tracking).where(Tracking.id == id).values(track=name))
    await session.commit()