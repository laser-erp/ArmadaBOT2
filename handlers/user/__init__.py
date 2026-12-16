from aiogram import Dispatcher
from handlers.user.start import register_user_start
from handlers.user.cabinet import register_user_cabinet
from handlers.user.eto import register_user_eto
from handlers.user.shift import register_user_shift
from handlers.user.tracking import register_user_tracking
from handlers.user.menu_commands import register_menu_commands
from handlers.user.expense import register_user_expense
from handlers.user.zayavka_accept import register_user_zayavka_accept
from handlers.user.wait_hint import register_wait_hint
from handlers.user.msg_delete import register_user_msg_delete


def register_user(dp: Dispatcher):
    register_menu_commands(dp)
    register_user_expense(dp)
    register_user_start(dp)
    register_user_cabinet(dp)
    register_user_eto(dp)
    register_user_shift(dp)
    register_user_tracking(dp)
    register_user_zayavka_accept(dp)
    register_user_msg_delete(dp)  # 16.12: «🗑 Убрать» — до fallback-подсказки
    register_wait_hint(dp)  # 15.12: последним — если кнопка не обработана, сказать, чего ждёт бот
