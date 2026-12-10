"""«📄 Ф103» — список партии по запросу (Евгений 8.12: оператор ни разу не просил, зачем печатать каждый раз; но если
попросит — нужна распечатанная). Кнопка под сообщением об оформлении письма: нажали — пришёл PDF."""
import io

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardButton, InputFile

import config
from utils.busy import run


def button(tid):
    return InlineKeyboardButton(text='📄 Ф103 (если оператор попросит)', callback_data=f'f103_{tid}')


def fetch(tid):
    """PDF Ф103 партии письма по заказу → bytes или None."""
    from utils import pochta_otpravka as po
    let = po.letter(f'armada-{tid}')
    if not let.get('batch'):
        return None
    r = po._call('GET', f'/1.0/forms/{let["batch"]}/f103pdf')
    return r.content if r.content[:4] == b'%PDF' else None


async def send(query: CallbackQuery):
    tid = query.data[len('f103_'):]
    try:
        data = await run(fetch, tid)
    except Exception as e:
        await query.message.answer(f'❌ Почта не отдала Ф103: {str(e)[:200]}')
        return
    if not data:
        await query.message.answer(f'Ф103 по заказу №{tid} не нашёл: письмо оформлено не ботом или партия ещё не создана.')
        return
    await query.message.answer_document(InputFile(io.BytesIO(data), filename=f'f103-{tid}.pdf'),
                                        caption='Ф103 (список партии) — распечатайте 2 экземпляра, если оператор попросит.')


def register_f103(dp: Dispatcher):
    dp.register_callback_query_handler(send, lambda c: c.from_user.id in config.admin and c.data.startswith('f103_'), state='*')
