from types import SimpleNamespace

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery
import config
from keyboard.key_admin import admin_menu, admin_people_menu, admin_more_menu
from utils.service import choose_menu


async def start_admin(message: Message, state: FSMContext):
    if message.chat.id in config.admin:
        await state.finish()
        await message.answer('\u0414\u043e\u0431\u0440\u043e \u043f\u043e\u0436\u0430\u043b\u043e\u0432\u0430\u0442\u044c \u0432 \u0430\u0434\u043c\u0438\u043d-\u043f\u0430\u043d\u0435\u043b\u044c!', reply_markup=admin_menu())


async def start_admin_query(query: CallbackQuery, state: FSMContext):
    if query.from_user.id in config.admin:
        await state.finish()
        await query.message.answer('\u0414\u043e\u0431\u0440\u043e \u043f\u043e\u0436\u0430\u043b\u043e\u0432\u0430\u0442\u044c \u0432 \u0430\u0434\u043c\u0438\u043d-\u043f\u0430\u043d\u0435\u043b\u044c!', reply_markup=admin_menu())


async def driver_mode(query: CallbackQuery, state: FSMContext, db):
    if query.from_user.id not in config.admin:
        return
    await state.finish()
    markup = await choose_menu(query.from_user.id, db)
    await query.message.answer('\U0001f69b \u041f\u0435\u0440\u0435\u043a\u043b\u044e\u0447\u0435\u043d\u043e \u0432 \u0440\u0435\u0436\u0438\u043c \u0432\u043e\u0434\u0438\u0442\u0435\u043b\u044f', reply_markup=markup)


async def cmd_driver(message: Message, state: FSMContext, db):
    """/driver — «🚛 Режим водителя» из меню Telegram (Евгений 24.11)."""
    await driver_mode(SimpleNamespace(message=message, from_user=message.from_user), state, db)


async def people_menu(query: CallbackQuery):
    if query.from_user.id in config.admin:
        await query.message.answer('👥 Водители и машины', reply_markup=admin_people_menu())


async def more_menu(query: CallbackQuery):
    if query.from_user.id in config.admin:
        await query.message.answer('⚙️ Ещё', reply_markup=admin_more_menu())


async def menu_close(query: CallbackQuery, state: FSMContext):
    """3.12 (Евгений: «во всех меню кнопка Назад должна так работать»): «🔙 Назад» закрывает это меню — сообщение
    убираем из чата, ничего заново не присылаем (меню, из которого пришли, остаётся выше)."""
    await state.finish()
    try:
        await query.message.delete()
    except Exception as e:  # 7.12 (Евгений, скрин: «нажал Назад, ещё осталось») — почему не удалилось, видно в журнале
        import logging
        logging.warning('Назад: сообщение %s не удалилось: %s %s', getattr(query.message, 'message_id', ''), type(e).__name__, str(e)[:200])
        try:
            await query.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
    try:
        await query.answer()
    except Exception:
        pass


def register_admin_start(dp: Dispatcher):
    dp.register_callback_query_handler(menu_close, lambda call: call.data == 'menu_close', state='*')
    dp.register_message_handler(start_admin, commands=["admin"], state="*")
    dp.register_callback_query_handler(start_admin_query, lambda call: call.data == "start_admin_query")
    dp.register_callback_query_handler(driver_mode, lambda call: call.data == "driver_mode")
    dp.register_message_handler(cmd_driver, commands=["driver"], state="*")
    dp.register_callback_query_handler(people_menu, lambda call: call.data == "adm_people", state="*")
    dp.register_callback_query_handler(more_menu, lambda call: call.data == "adm_more", state="*")
