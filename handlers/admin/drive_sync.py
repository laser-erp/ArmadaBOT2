"""/drive — догрузить документы водителей на Google Диск и проставить ссылки в таблице (utils/drive_backfill)."""
from aiogram import Dispatcher
from aiogram.types import Message

import config
from utils.busy import busy, run


async def drive_cmd(message: Message):
    from utils import drive_backfill as db
    async with busy(message, 'Загружаю документы водителей на Диск…'):
        done, err = await run(db.backfill)
    if err:
        who = db.service_email()
        await message.answer(('✅ Загружено: ' + ', '.join(done) + '\n\n' if done else '')
                             + f'❌ Диск не принял: {err}\n\nПроверьте, что папка «Документы по перевозкам» открыта для '
                             f'{who or "почты бота"} (Поделиться → Редактор), и повторите /drive.')
        return
    await message.answer('✅ Загружено: ' + ', '.join(done) if done else 'Всё уже на Диске — нечего догружать.')


def register_drive_sync(dp: Dispatcher):
    dp.register_message_handler(drive_cmd, lambda m: m.from_user.id in config.admin, commands=['drive'], state='*')
