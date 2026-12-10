"""Разово 2.12 (Евгений: «делаем первый вариант»): баланс Наволоцкого Е.Н. (он же Евгений) в боте был 42 759 ₽ —
бот не знал о наличных от заказчиков (43 500) и снятии с р/с 27.11 (34 700), а чеки за свой счёт (16 694) не учитывал.
Расчёт на 02.12 (docs/ЖУРНАЛ.md): начислено 55 359 + возмещения 16 694 = 72 053; получено 78 200 → долг фирме 6 147.
Правка — сдвигом: −(42 759 + 6 147) = −48 906, чтобы рейсы, начисленные до нажатия «Обновить», не потерялись."""
import asyncio
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import config  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

UID, SHIFT = 5803525583, -48906


async def main():
    e = create_async_engine(config.DATABASE_URL)
    async with e.begin() as c:
        was = (await c.execute(text('select balance from rider where user_id = :u'), {'u': UID})).scalar()
        if was is None:
            print('Баланс: водитель не найден — ничего не менял')
            return
        await c.execute(text('update rider set balance = :b where user_id = :u'), {'b': was + SHIFT, 'u': UID})
        print(f'Баланс Наволоцкого Е.Н.: было {was}, стало {was + SHIFT}')
    await e.dispose()

asyncio.run(main())
