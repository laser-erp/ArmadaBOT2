import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.contrib.fsm_storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeChat
from aiogram.utils.exceptions import TerminatedByOtherGetUpdates, ConflictError
from config import *
from handlers.user import register_user
from handlers.admin import register_admin
from middlewares.db import DbMiddleware
from utils.db_connection import create_session_factory
from utils.scheduler import add_jobs

def register_all_handlers(dp):
    from handlers.cmd_reset import register_cmd_reset  # 3.12: команда меню отменяет незаконченный шаг — первым
    register_cmd_reset(dp)
    from maxbot.commands import register_max  # 1.12: бот в MAX — /max_token, /max (код привязки)
    register_max(dp)
    register_admin(dp)
    register_user(dp)
    from handlers.admin.file_fallback import register_file_fallback  # 1.12: последним — фото на любом шаге не теряется
    register_file_fallback(dp)

async def missed_tg(bot):
    """Вместо dp.skip_updates(): забрать накопившееся, ответить «бот обновлялся — повторите», отметить прочитанным."""
    from utils import missed
    try:
        ups = await bot.get_updates(timeout=0)
        if ups:
            await bot.get_updates(offset=ups[-1].update_id + 1, timeout=0)
        for who, text in missed.group(missed.from_tg(ups)).items():
            try:
                await bot.send_message(who, text)
            except Exception:
                logging.warning('Не ответили %s о пропущенном при обновлении', who)
    except Exception:
        logging.exception('Пропущенное при обновлении')


def register_all_middlewares(dp):
    dp.setup_middleware(DbMiddleware())
    from middlewares.feedback import FeedbackMiddleware
    dp.setup_middleware(FeedbackMiddleware())  # 19.11: мгновенный ответ на кнопку + «печатает…»
    from middlewares.zv_tag import ZvTagMiddleware
    dp.setup_middleware(ZvTagMiddleware())  # 1.12: кнопки карточки заявки помнят свою заявку

async def main():
    logging.basicConfig(level=logging.INFO)
    from utils import single_instance  # 15.12: один экземпляр (watchdog + обновление = TerminatedByOtherGetUpdates)
    if not single_instance.acquire():
        logging.warning('Другой экземпляр бота уже работает — выхожу (обновление/watchdog).')
        return
    from utils.learn_log import install  # 30.11: ошибки → лист «Бот: журнал» (Claude читает и доучивает)
    install()
    logging.info("Starting Bot")
    from utils.fsm_store import SavedStorage  # 1.12: шаг водителя переживает обновление бота
    storage = SavedStorage()

    from maxbot.routing import RoutingBot, poll  # 1.12: тот же бот в MAX (в Telegram — без изменений)
    bot = RoutingBot(token=bot_api, disable_web_page_preview=True)  # 8.12: «ATI.SU» в тексте — Telegram подставлял рекламное превью
    dp = Dispatcher(bot, storage=storage)
    bot["session_factory"] = session_factory = create_session_factory(DATABASE_URL)
    bot['bot'] = bot
    bot_info = await bot.get_me()
    logging.info(f'Name: {bot_info["first_name"]}, username: {bot_info["username"]}')
    register_all_handlers(dp)
    from handlers.user.menu_commands import setup_commands
    await setup_commands(bot, admin)
    register_all_middlewares(dp)
    sheduler = add_jobs(bot, session_factory)
    try:  # 9.12: «⏳ Обновляю…» — бот поднялся, значит обновился: убрать плашку
        from utils import ephemeral
        ephemeral.expire('upd_wait')
    except Exception:
        logging.exception('Плашка «Обновляю»')
    try:  # 1.12: закреп «есть обновление» — только когда есть новое (после обновления — снимается)
        from handlers.admin.self_update import sync_pin
        await sync_pin(bot)
    except Exception:
        logging.exception('Закреп «Есть обновление»')
    try:  # 17.12: досылка бот → АРМАДА (карточки заказчиков и оплаты/документы), в фоне
        from utils import armada_sync, armada_paycal
        armada_sync.push_all_clients_bg()
        armada_sync.push_recent_requests_bg()
        armada_paycal.push_all_bg()
    except Exception:
        logging.exception('АРМАДА: стартовая досылка')

    try:
        sheduler.start()
        from utils import ephemeral
        asyncio.create_task(ephemeral.loop())  # 7.12: сообщения об обновлении исчезают
        max_task = asyncio.create_task(poll(dp))  # 1.12: события MAX → те же обработчики
        # Retry polling on 409 Conflict (other instance disconnected but session still alive)
        max_retries = 5
        for attempt in range(max_retries):
            try:
                await missed_tg(bot)  # 7.12: пришедшее во время выкладки не выполняем, но каждому — «повторите»
                await dp.start_polling(reset_webhook=True)
                break
            except (TerminatedByOtherGetUpdates, ConflictError) as e:
                logging.warning(f"Polling conflict (attempt {attempt+1}/{max_retries}): {e}")
                if attempt < max_retries - 1:
                    wait = 10 * (attempt + 1)
                    logging.info(f"Waiting {wait}s before retry...")
                    await asyncio.sleep(wait)
                else:
                    logging.error("Max retries reached, giving up")
                    raise
    finally:
        max_task.cancel() if 'max_task' in locals() else None
        await dp.storage.close()
        await dp.storage.wait_closed()

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logging.error("Bot stopped!")
