"""🖨 Печать пакетом (Евгений 1.12: «мне нужно распечатывать документы пакетом — к заказу кнопка: счёт, акт и бланк на
конверт»). /pechat 16 или кнопка «🖨 Печать: счёт, акт, конверт» — ОДИН PDF: счёт и акт (только с логотипом — подпись и
печать на оригиналах ставят от руки), подписанная договор-заявка (7.12, Евгений: «та, что отправляли заказчику на почту»),
бланк конверта от «Почта Бизнес», Ф103 (если письмо оформлено ботом). Чего нет — бот так и пишет."""
import io

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardButton, InputFile, Message

import config
from utils.busy import busy, run


def button(tid):
    return InlineKeyboardButton(text='🖨 Печать: счёт, акт, заявка, конверт', callback_data=f'prn_{tid}')


def _doc(tid):
    """Счёт/акт заказа из банка (bank_store 'docs'): по ключу t<номер> или полю track_id."""
    from utils import bank_store
    docs = bank_store.load('docs')
    return docs.get(f't{tid}') or next((d for d in docs.values() if str(d.get('track_id')) == str(tid)), {})


def print_zayavka(t):
    """Договор-заявка заказа для печати: исходный файл заявки без подписи и печати, но с оговоркой (Евгений 8.12:
    подпись и печать ставите на бумаге сами) → PDF-байты или None."""
    import os
    from utils import zayavka_queue as zq
    meta = (zq.for_track(t)[1] or {})
    src = meta.get('src') or ''
    if not src or not os.path.exists(src):
        return None
    from utils.pdf_sign import print_copy
    return print_copy(src)


def parts(tid):
    """→ ([(название, pdf bytes)], [чего нет])."""
    out, lack = [], []
    try:
        from utils import pochta_otpravka as po
        let = po.letter(f'armada-{tid}') if po.ready() else {}
    except Exception:
        po, let = None, {}
    tids = let.get('tids') or [str(tid)]  # 1.12: одно письмо на несколько заказов — счета и акты всех
    from utils import trip_state
    st = trip_state.state(tid)  # 2.12: наличные — счёт и акт не нужны; письмо отправлено вручную — конверт не нужен
    if st['cash']:
        lack.append('ℹ️ оплата наличными — счёт и акт не нужны')
    try:
        from utils import bank_store, pdf_brand, tochka
        code = bank_store.load('state').get('code')
        seen = set()  # общий счёт на два рейса — печатаем один раз
        for t in tids:
            doc, sfx = _doc(t), (f' №{t}' if len(tids) > 1 else '')
            for k, title in (('bill', 'Счёт'), ('act', 'Акт')):
                if doc.get(k) in seen:
                    continue
                seen.add(doc.get(k))
                if doc.get(k):  # оригиналы — подпись и печать от руки, только логотип
                    out.append((title + sfx, pdf_brand.apply(tochka.pdf(k, code, doc[k]), k, signed=False)))
                elif not st['cash']:
                    lack.append(f'{title.lower()}{sfx} (не выставлен в боте)')
    except Exception as e:
        lack.append(f'счёт/акт: банк не ответил ({str(e)[:80]})')
    try:  # 7.12: подписанная договор-заявка — та же, что ушла заказчику
        for t in tids:
            sfx = f' №{t}' if len(tids) > 1 else ''
            z = print_zayavka(t)
            if z:
                out.append(('Договор-заявка' + sfx, z))
            else:
                lack.append(('ℹ️ ' if st['cash'] else '') + f'договор-заявка{sfx}: файла заявки нет — пришлите её в бот («🗂 Последние заявки»)')
    except Exception as e:
        lack.append(f'договор-заявка: не собрал ({str(e)[:80]})')
    try:
        if let.get('id'):
            r = po._call('GET', f'/1.0/forms/{let["id"]}/forms')
            out.append(('Конверт', r.content))
            # 8.12: Ф103 в пакет не кладём — для приёма не нужна, оператор ни разу не просил (кнопка «📄 Ф103»)
        elif st['track']:
            lack.append(f'ℹ️ оригиналы уже отправлены почтой, трек {st["track"]} — конверт не нужен')
        else:
            lack.append('конверт (письмо не оформлено — /pismo)')
    except Exception as e:
        lack.append(f'конверт: Почта не ответила ({str(e)[:80]})')
    return [(t, b) for t, b in out if b and b[:4] == b'%PDF'], lack


def merge(pdfs):
    import pymupdf
    book = pymupdf.open()
    for _, data in pdfs:
        with pymupdf.open(stream=data, filetype='pdf') as part:
            book.insert_pdf(part)
    return book.tobytes()


async def send(message, tid):
    async with busy(message, 'Собираю документы для печати…'):
        pdfs, lack = await run(parts, tid)
        data = await run(merge, pdfs) if pdfs else None
    if data:
        await message.answer_document(InputFile(io.BytesIO(data), filename=f'pechat-zakaz-{tid}.pdf'),
                                      caption='🖨 ' + ', '.join(t for t, _ in pdfs) + ' — одним файлом, откройте и «Печать».')
    notes = [x[2:].strip() for x in lack if x.startswith('ℹ️')]
    lack = [x for x in lack if not x.startswith('ℹ️')]
    text = ('Нет: ' + '; '.join(lack)) if lack else '✅ Всё в одном файле.' if data else f'По заказу №{tid} печатать нечего.'
    await message.answer(text + ''.join(f'\n• {n}' for n in notes))


async def pechat_cmd(message: Message):
    tid = (message.get_args() or '').strip().lstrip('№')
    if not tid.isdigit():
        await message.answer('Напишите номер заказа: /pechat 16')
        return
    await send(message, tid)


async def pechat_btn(query: CallbackQuery):
    await send(query.message, query.data[len('prn_'):])


def register_print_pack(dp: Dispatcher):
    admin = lambda x: x.from_user.id in config.admin  # noqa: E731
    dp.register_message_handler(pechat_cmd, admin, commands=['pechat'], state='*')
    dp.register_callback_query_handler(pechat_btn, lambda c: admin(c) and c.data.startswith('prn_'), state='*')
