"""🖋 Подпись, печать, логотип для счетов и актов (Евгений 25.11). Админ присылает фото/файл — бот убирает белый фон
(фото на белом листе тоже подойдёт), обрезает поля и хранит в files/brand/ (только на сервере, не в git)."""
import io
import os

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, InputFile, Message

import config
from utils.busy import run
from utils.pdf_brand import DIR

KINDS = {'sign': 'подпись', 'stamp': 'печать', 'logo': 'логотип'}


async def menu(query: CallbackQuery):
    if query.from_user.id not in config.admin:
        return
    have = [f'{"✅" if os.path.exists(os.path.join(DIR, k + ".png")) else "—"} {v}' for k, v in KINDS.items()]
    m = InlineKeyboardMarkup(row_width=3).add(
        *[InlineKeyboardButton(text=v.capitalize(), callback_data=f'brand_{k}') for k, v in KINDS.items()])
    m.add(InlineKeyboardButton(text='✉️ Подпись в письме', callback_data='msign_menu'))  # 26.11
    await query.message.answer('🖋 Для счетов и актов:\n' + '\n'.join(have) + '\n\nЧто загрузить?', reply_markup=m)


async def ask(query: CallbackQuery, state: FSMContext):
    kind = query.data[len('brand_'):]
    await state.update_data(brand=kind)
    await state.set_state('brand_wait')
    await query.message.answer(f'Пришлите {KINDS[kind]}: PNG на прозрачном фоне или чёткое фото на белом листе.')


def clean(raw):
    """Белый/светлый фон → прозрачный, обрезать пустые поля."""
    from PIL import Image
    img = Image.open(io.BytesIO(raw)).convert('RGBA')
    px = [(r, g, b, 0) if r > 200 and g > 200 and b > 200 else (r, g, b, a) for r, g, b, a in img.getdata()]
    img.putdata(px)
    box = img.getbbox()
    img = img.crop(box) if box else img
    img.thumbnail((900, 900))
    out = io.BytesIO()
    img.save(out, 'PNG')
    return out.getvalue()


async def got(message: Message, state: FSMContext):
    kind = (await state.get_data()).get('brand')
    src = message.document or (message.photo[-1] if message.photo else None)
    if not src or kind not in KINDS:
        await message.answer('Нужна картинка (фото или файл).')
        return
    buf = io.BytesIO()
    await src.download(destination_file=buf)
    png = await run(clean, buf.getvalue())
    os.makedirs(DIR, exist_ok=True)
    with open(os.path.join(DIR, kind + '.png'), 'wb') as f:
        f.write(png)
    await state.reset_state(with_data=False)
    await message.answer_document(InputFile(io.BytesIO(png), filename=f'{kind}.png'),
                                  caption=f'✅ {KINDS[kind].capitalize()} — сохранено, так встанет в документ.')


def register_brand(dp: Dispatcher):
    dp.register_callback_query_handler(menu, lambda c: c.data == 'brand_menu', state='*')
    dp.register_callback_query_handler(ask, lambda c: c.data in ('brand_sign', 'brand_stamp', 'brand_logo'), state='*')
    dp.register_message_handler(got, state='brand_wait', content_types=['photo', 'document'])
