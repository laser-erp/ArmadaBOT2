"""✏️ Назначение платежа в счёте и акте (Евгений 7.12: «на этом шаге должна быть возможность отредактировать назначение
платежа»). Бот собирает текст сам («Транспортные услуги бортовым автомобилем по маршруту: …»); здесь его можно заменить
своим для этого заказа/заявки. Сохраняется в bank_store «purpose» и подставляется и в счёт, и в акт (bank_docs.text_line).
«-» — вернуть текст как в заявке."""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, Message

import config
from utils import bank_store


async def ask(query: CallbackQuery, state: FSMContext):
    from utils import bank_docs
    from utils.busy import run
    key = query.data[len('bkpu_'):]
    info = await run(bank_docs.gather, key)
    await state.update_data(bk_pkey=key)
    await state.set_state('bk_purpose')
    await query.message.answer('Текущее назначение платежа:\n' + bank_docs.text_line(info)
                               + '\n\nПришлите новый текст одним сообщением (он пойдёт и в счёт, и в акт). '
                                 '«-» — вернуть как в заявке.')


async def got(message: Message, state: FSMContext):
    from handlers.admin.bank_docs import menu
    key = (await state.get_data()).get('bk_pkey')
    await state.reset_state(with_data=False)
    if not key:
        return
    text = (message.text or '').strip()
    store = bank_store.load('purpose')
    if text in ('-', '—', ''):
        store.pop(key, None)
        head = '↩️ Назначение платежа — как в заявке.\n\n'
    else:
        store[key] = text[:500]
        head = '✅ Назначение платежа изменено.\n\n'
    bank_store.save('purpose', store)
    await menu(message, key, head=head)


def override(key):
    """Своё назначение платежа для заказа/заявки или ''."""
    try:
        return str(bank_store.load('purpose').get(key) or '')
    except Exception:
        return ''


def register_bank_purpose(dp: Dispatcher):
    dp.register_callback_query_handler(ask, lambda c: c.from_user.id in config.admin and c.data.startswith('bkpu_'), state='*')
    dp.register_message_handler(got, lambda m: m.from_user.id in config.admin, state='bk_purpose')
