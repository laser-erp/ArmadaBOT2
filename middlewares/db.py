from aiogram.dispatcher.middlewares import LifetimeControllerMiddleware


class DbMiddleware(LifetimeControllerMiddleware):
    skip_patterns = ["error", "update"]

    async def pre_process(self, obj, data, *args):
        session_factory = obj.bot.get("session_factory")
        bot = obj.bot.get("bot")
        session = session_factory()
        data["db"] = session
        data['bot'] = bot

    async def post_process(self, obj, data, *args):
        if data.get("db", None):
            session = data.get("db")
            await session.close()