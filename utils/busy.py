"""«⏳ Записываю…» на время долгой работы (Google Таблица — 2–5 с) и запуск таких вызовов в отдельном потоке.

Раньше запись в таблицу шла прямо в боте, и пока она шла, бот не отвечал НИКОМУ — казалось, что завис (19.11).
"""
import asyncio
from contextlib import asynccontextmanager


@asynccontextmanager
async def busy(message, text):
    note = None
    try:
        note = await message.answer(f'⏳ {text}')
    except Exception:
        pass
    try:
        yield
    finally:
        if note:
            try:
                await note.delete()
            except Exception:
                pass


async def run(fn, *args, **kwargs):
    """Синхронный вызов (gspread, Диск) — в отдельном потоке, чтобы бот продолжал отвечать остальным."""
    return await asyncio.to_thread(fn, *args, **kwargs)
