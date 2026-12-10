"""Разово 25.11: заказ №12 выполнялся по заявке Лунева (09:15), а бот связал его с заявкой АТП-15 (14:00) —
очередь шла по времени отправки. Перевязываем: №12 ↔ Лунев, АТП-15 снова открыта (под заказ на 14:00);
маршрут заказа №12 в базе — Лунева (в таблице уже исправлен 25.11 09:38). Запускает deploy/self_update.sh один раз."""
import asyncio
import datetime
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import zayavka_store as store  # noqa: E402

ROUTE = 'г.Санкт-Петербург, Волго-Донской пр., д.1 (ТДК-Петербург) → г. Санкт-Петербург, Ольгинская дорога д.3/20с1'


def pick(word):
    out = []
    for z in sorted(os.listdir(store.BASE)):
        m = store.load(z)
        f = m.get('fields', {})
        if word in (f.get('customer') or '') and '25.11' in (f.get('date') or '') and not m.get('replaced_by'):
            out.append((z, m))
    return out


def main():
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    was_done = False
    for z, m in pick('АТП-15'):
        if str(m.get('track_id') or '') == '12':
            was_done = was_done or bool(m.get('done'))
            store.save(z, track_id=None, done=False, done_at=None)
            print('АТП-15 открыта снова:', z)
    lunev = pick('Лунев')
    if lunev:
        z, m = lunev[-1]
        store.save(z, track_id=12, sent=True, queued=False, sent_at=m.get('sent_at') or now,
                   accepted_at=m.get('accepted_at') or now, done=was_done or bool(m.get('done')))
        print('Лунев ↔ заказ 12:', z, 'выполнена' if was_done else '')

    async def db():
        import config
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine
        e = create_async_engine(config.DATABASE_URL)
        async with e.begin() as c:
            await c.execute(text('update tracking set track = :r where id = 12'), {'r': ROUTE})
        await e.dispose()
        print('база: маршрут заказа 12 исправлен')
    asyncio.run(db())


main()
