import os
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession
from keyboard.key_admin import upload_document, back_menu_upload
from gs.drive import create_folder, upload_file
from gs.gs import write_document


async def update_inform_document(message: Message, db: AsyncSession, state: FSMContext):
    async with state.proxy() as data:
        track = data['track']
    if not os.path.isdir(f'files/{track.id}'):
        os.mkdir(f"files/{track.id}")
    if message.content_type == 'photo':
        await message.photo[-1].download(destination_file=f"files/{track.id}/{message.photo[-1].file_unique_id}.jpg")
    await message.answer('\u0415\u0441\u043b\u0438 \u0435\u0441\u0442\u044c \u0435\u0449\u0435 \u0434\u043e\u043a\u0443\u043c\u0435\u043d\u0442\u044b \u043f\u043e \u0437\u0430\u043a\u0430\u0437\u0443, \u0442\u043e \u043d\u0430\u0436\u043c\u0438\u0442\u0435 \u0437\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u044c \u0438 \u043f\u0440\u0438\u043a\u0440\u0435\u043f\u0438\u0442\u0435 \u0444\u0430\u0439\u043b\u044b. \u0415\u0441\u043b\u0438 \u0434\u043e\u043a\u0443\u043c\u0435\u043d\u0442\u043e\u0432 \u0431\u043e\u043b\u044c\u0448\u0435 \u043d\u0435\u0442, \u043d\u0430\u0436\u043c\u0438\u0442\u0435 \u043a\u043d\u043e\u043f\u043a\u0443 "\u0417\u0430\u0432\u0435\u0440\u0448\u0438\u0442\u044c \u0437\u0430\u0433\u0440\u0443\u0437\u043a\u0443"', reply_markup=upload_document())


async def end_document(query: CallbackQuery, db: AsyncSession, state: FSMContext):
    async with state.proxy() as data:
        track = data['track']
    await state.finish()
    folder_id = create_folder(str(track.id))
    for filename in os.listdir(f'files/{str(track.id)}'):
        upload_file(f'files/{str(track.id)}/{filename}', folder_id)
    write_document(str(track.id), f'https://drive.google.com/drive/u/0/folders/{folder_id}')
    await query.message.answer('\u041f\u043e\u0437\u0434\u0440\u0430\u0432\u043b\u044f\u0435\u043c! \u0412\u044b \u0434\u043e\u0431\u0430\u0432\u0438\u043b\u0438 \u0434\u043e\u043a\u0443\u043c\u0435\u043d\u0442\u044b', reply_markup=back_menu_upload(track.id))
    await state.finish()


def register_admin_docs(dp: Dispatcher):
    dp.register_callback_query_handler(end_document, lambda call: call.data == "end_document", state="*")
    dp.register_message_handler(update_inform_document, state='update_inform_document', content_types=['document', 'photo'])
