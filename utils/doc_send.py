"""Отправка файла с повтором (11.12: MAX не ответил вовремя — путевой лист не дошёл, а бот молчал).
Сеть до MAX рвётся на секунды; три попытки с паузой закрывают почти все такие случаи."""
import asyncio
import io
import logging

ATTEMPTS = 3
PAUSE = 2.0  # пауза растёт: 2, 4, 6 с


async def send_document(bot, chat_id, data, filename, caption='', keyboard=None):
    """data — байты PDF. True, если ушло; иначе False (решение «что сказать» — за вызывающим)."""
    from aiogram.types import InputFile
    for attempt in range(ATTEMPTS):
        try:
            await bot.send_document(chat_id, InputFile(io.BytesIO(data), filename=filename),
                                    caption=caption, reply_markup=keyboard)
            return True
        except Exception:
            logging.exception('Файл %s: попытка %s из %s не удалась', filename, attempt + 1, ATTEMPTS)
            if attempt + 1 < ATTEMPTS:
                await asyncio.sleep(PAUSE * (attempt + 1))
    return False
