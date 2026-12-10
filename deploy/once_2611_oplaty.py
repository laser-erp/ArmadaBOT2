"""Разово 26.11: оплаты из выписки Точки с 01.11.2026 → «Дата оплаты» в «Платёжный календарь» (только однозначные).
Итог — админам в бот."""
import datetime
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store, pay_match, tochka  # noqa: E402

st = bank_store.load('state')
if not st.get('account'):
    st['account'], st['code'] = tochka.account()
txs = tochka.incoming(tochka.statement(st['account'], '2026-11-01', datetime.date.today().isoformat(), wait=120))
done = pay_match.run(txs)
text = (f'📅 Платёжный календарь: в выписке с 01.11 — {len(txs)} поступлений.\n'
        + ('\n'.join(done) if done else 'Однозначных совпадений со строками без оплаты нет.'))
print(text)
try:
    import asyncio
    import config
    from aiogram import Bot

    async def send():
        bot = Bot(token=config.bot_api)
        for a in config.admin:
            await bot.send_message(a, text[:4000])
        await (await bot.get_session()).close()
    asyncio.run(send())
except Exception as e:
    print('в бот не отправил:', e)
