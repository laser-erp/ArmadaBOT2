"""/pochta_token — токен API трекинга Почты боту (Евгений 1.12: настройки «Почта Бизнес» → Интеграция → API Трекинга).
Админ присылает токен сообщением — бот сразу УДАЛЯЕТ это сообщение из чата, хранит токен только на сервере
(files/pochta_token.json, не в git), пробует трек «Ракеты» и отвечает итогом. Дальше треки календаря — через API."""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message

import config
from utils.busy import run


async def ask(message: Message, state: FSMContext):
    await state.set_state('pochta_token')
    await message.answer('Скопируйте «Токен авторизации» из «Почта Бизнес» → Настройки → Интеграция → API Трекинга и '
                         'пришлите сюда одним сообщением. Я сразу удалю его из чата и сохраню только на сервере.')


async def got(message: Message, state: FSMContext):
    from utils import pochta_token as pt
    token = pt.find(message.text or '')
    try:
        await message.delete()  # токен в чате не оставляем
    except Exception:
        pass
    await state.reset_state(with_data=False)
    if not token:
        await message.answer('Не похоже на токен трекинга (он начинается на «eyJ…»). Сообщение удалил. '
                             'Попробуйте ещё раз: /pochta_token')
        return
    good = await run(pt.probe, token)
    pt.save(token=token, mode=good)
    await message.answer('🔐 Токен сохранил на сервере, сообщение с ним удалил.\n'
                         + ('✅ Почта отвечает — трижды в день проверяю треки из «Платёжного календаря» '
                            '(вручено → дата «Получение», срок оплаты считается сам).' if good else
                            '⚠️ Почта пока не приняла запрос (в кабинете может быть «0 из 0» запросов — лимит не '
                            'назначен). Токен сохранил; ответ Почты передал Claude.'))


def register_pochta_token(dp: Dispatcher):
    dp.register_message_handler(ask, lambda m: m.from_user.id in config.admin, commands=['pochta_token'], state='*')
    dp.register_message_handler(got, state='pochta_token')
