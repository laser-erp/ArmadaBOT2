"""📤 Данные перевозчика одной кнопкой (Евгений 26.11: «еду за рулём… звонят — присылай данные… одной кнопкой,
письмо в фирменном стиле»). Главное меню «📤 Данные перевозчика» → адрес (последние — кнопками) → письмо от info@
с договором аренды, СТС, ВУ, карточкой. Пакет меняется там же: «📁 Изменить пакет документов» (30.11)."""
import re

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message
from sqlalchemy.ext.asyncio import AsyncSession

import config
from utils import bank_store, pack_store
from utils.busy import run

EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


from utils.firm import firm_of  # 8.12: вынесено в utils (нужно и экранам выбора адреса)


async def send_menu(query: CallbackQuery, state: FSMContext):
    if query.from_user.id not in config.admin:
        return
    if not pack_store.items() and not pack_store.has_driver_docs():
        await query.message.answer('📁 Пакет пуст — загрузите один раз (кнопка ниже).',
                                   reply_markup=InlineKeyboardMarkup().add(_btn('📁 Загрузить пакет', 'pk_menu')))
        return
    recent = bank_store.load('pack_sent').get('recent', [])[:4]
    m = InlineKeyboardMarkup(row_width=1)
    m.add(*[_btn(f'📤 {firm_of(a)}', f'pk_to_{i}') for i, a in enumerate(recent)])
    from handlers.admin.doc_share import buttons as share  # 7.12: в мессенджер — себе переслать или заказчику
    m.add(*share('pk', '0'))
    m.add(_btn('📁 Изменить пакет документов', 'pk_menu'))  # 30.11: отдельной кнопки в «Ещё» больше нет
    m.add(_btn('🔙 Назад', 'menu_close'))  # 3.12 (Евгений): выход без отправки
    await state.set_state('pk_addr')
    names = ', '.join(label for label, _ in pack_store.grouped())
    if pack_store.has_driver_docs():
        names = ', '.join(x for x in (names, 'Паспорт и прописка водителя') if x)
    await query.message.answer(f'📤 Данные перевозчика ({names}).\nКуда отправить? Напишите почту '
                                   '(можно вставить текст с почтой целиком)' + (' или выберите:' if recent else '.'),
                                   reply_markup=m)


async def to_recent(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    recent = bank_store.load('pack_sent').get('recent', [])
    i = int(query.data[len('pk_to_'):])
    if i < len(recent):
        await state.reset_state(with_data=False)
        await _send(query.message, recent[i], db)


async def got_addr(message: Message, state: FSMContext, db: AsyncSession):
    m = EMAIL.search(message.text or '')
    if not m:
        await message.answer('Не вижу почту. Пришлите адрес, например logist@company.ru')
        return
    await state.reset_state(with_data=False)
    await _send(message, m.group().strip('.').lower(), db)


async def _car(db):
    try:
        from utils.db_query import get_all_car
        from gs.expenses import pretty_number
        cars = await get_all_car(db)
        return pretty_number(cars[0].number) if len(cars) == 1 else ''
    except Exception:
        return ''


async def _driver(db):
    """Водитель для письма: выбранный в пакете, иначе — единственный водитель в боте (Евгений 26.11)."""
    if pack_store.driver():
        return pack_store.driver()
    try:
        from utils.db_query import get_users
        riders = await get_users(db)
        return riders[0].username if len(riders) == 1 else ''
    except Exception:
        return ''


async def _send(message, address, db):
    from utils import mailer, mail_sign
    if not all(mailer.settings('info')):
        await message.answer('❌ Нет пароля от info@ в настройках бота (IMAP_PASSWORD).')
        return
    subject, intro, rows, outro, files = pack_store.letter(await _car(db), await _driver(db))
    sign = mail_sign.info_text()
    body = intro + '\n' + ''.join(f'\n  📎 {x}' for x in rows) + '\n\n' + outro + '\n\n--\n' + sign
    try:
        data = [(name, open(path, 'rb').read()) for name, path in files]
        mid = await run(mailer.send, address, subject, body, data, '', (intro, rows, outro), sign, 'info')
    except Exception as e:
        import logging
        logging.exception('Данные перевозчика: не отправили на %s', address)  # 26.11: след ошибки — в bot.log
        hint = '\nПохоже на пароль от info@ с русской буквой — проверьте IMAP_PASSWORD.' \
            if isinstance(e, UnicodeEncodeError) else ''
        await message.answer(f'❌ Не отправилось: {str(e)[:200]}{hint}')
        return
    st = bank_store.load('pack_sent')
    st['recent'] = [address] + [a for a in st.get('recent', []) if a != address][:5]
    bank_store.save('pack_sent', st)
    sent = bank_store.load('mail_sent')  # ответ на это письмо тоже придёт в бот
    sent[mid] = {'key': '', 'subject': subject, 'to': address}
    bank_store.save('mail_sent', sent)
    await message.answer(f'📤 Отправлено с info@ на {address}: ' + ', '.join(label for label, _ in pack_store.grouped()))


def register_pack(dp: Dispatcher):
    dp.register_callback_query_handler(send_menu, lambda c: c.data == 'pk_send', state='*')
    dp.register_callback_query_handler(to_recent, lambda c: c.data.startswith('pk_to_'), state='*')
    dp.register_message_handler(got_addr, state='pk_addr')
    from handlers.admin.pack_upload import register_pack_upload  # загрузка пакета — по шагам (26.11)
    register_pack_upload(dp)
