"""Команда меню отменяет незаконченный шаг (3.12: в «📤 Данные перевозчика» бот ждал почту, Евгений нажал «☰ Меню» →
«Админ-панель» — бот принял «/admin» за адрес и ответил «Не вижу почту»). Регистрируется ПЕРВЫМ: любое сообщение-
команда («/…») сбрасывает шаг и идёт дальше (SkipHandler) — к своему обработчику команды, как без шага."""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.dispatcher.handler import SkipHandler
from aiogram.types import Message


async def reset(message: Message, state: FSMContext):
    if await state.get_state():
        await state.finish()
    raise SkipHandler()


def register_cmd_reset(dp: Dispatcher):
    dp.register_message_handler(reset, lambda m: (m.text or '').startswith('/'), state='*')
