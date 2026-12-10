"""Чистый чат заявки — «одна живая карточка» (Евгений 24.11: «отменённые действия нужно удалять, чтобы не
засирать чат»). После правки удаляем вопрос бота, ответ админа и старую карточку. Удалить можно только
сообщения младше 48 часов — старые просто остаются, без ошибки."""
from aiogram.dispatcher import FSMContext


async def drop(message):
    try:
        await message.delete()
    except Exception:  # старше 48 часов или уже удалено — не страшно
        pass


async def drop_id(bot, chat_id, message_id):
    if not message_id:
        return
    try:
        await bot.delete_message(chat_id, message_id)
    except Exception:
        pass


async def remember(state: FSMContext, key, message):
    """Запомнить сообщение бота (zv_card — карточка, zv_q — вопрос), чтобы потом удалить."""
    await state.update_data(**{key: message.message_id})


async def forget(state: FSMContext, key, bot, chat_id):
    """Удалить запомненное сообщение."""
    mid = (await state.get_data()).get(key)
    await state.update_data(**{key: None})
    await drop_id(bot, chat_id, mid)
