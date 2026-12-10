"""/tochka_token — новый ключ API банка Точка (Евгений 7.12: платёжки на подпись → нужен ключ с разрешением
CreatePaymentForSign). Сообщение с ключом бот сразу удаляет, хранит только на сервере (files/tochka_jwt.txt, не в git)."""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message

import config
from utils.busy import run


async def ask(message: Message, state: FSMContext):
    await state.set_state('tochka_token')
    await message.answer('Интернет-банк Точки → «Интеграции и API» → выпустите ключ с разрешениями: выписки и баланс, '
                         'счета и акты, и «Создание платежей на подпись». Пришлите ключ сюда одним сообщением — '
                         'я сразу удалю его из чата и сохраню только на сервере.')


async def got(message: Message, state: FSMContext):
    import re
    from utils import tochka
    t = re.sub(r'\s+', '', message.text or '')
    try:
        await message.delete()
    except Exception:
        pass
    await state.reset_state(with_data=False)
    if not re.fullmatch(r'eyJ[\w\-]+\.[\w\-]+\.[\w\-]+', t):
        await message.answer('Не похоже на ключ (он начинается на «eyJ…»). Сообщение удалил. Ещё раз: /tochka_token')
        return
    old = tochka.token()
    tochka.save_token(t)
    try:
        await run(tochka.account)
    except Exception as e:
        tochka.save_token(old) if old else None
        await message.answer(f'⚠️ Банк не принял ключ ({type(e).__name__}) — оставил прежний. Сообщение удалил.')
        return
    await message.answer('🔐 Ключ Точки сохранил на сервере, сообщение с ним удалил. Банк отвечает ✅')


def register_tochka_token(dp: Dispatcher):
    dp.register_message_handler(ask, lambda m: m.from_user.id in config.admin, commands=['tochka_token'], state='*')
    dp.register_message_handler(got, state='tochka_token')
