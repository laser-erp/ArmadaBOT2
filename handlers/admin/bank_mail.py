"""📧 Отправить счёт/акт заказчику на почту (перенесено из bank_docs.py 25.11 без изменений)."""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, Message

from utils import bank_bill_view, bank_store
from utils.busy import run
from utils import company  # 1.12: данные своей компании (utils/company.py)


def address_for(key, doc):
    """Куда слать документы (Евгений 1.12: «туда, откуда пришла заявка»): адрес письма с заявкой этого заказа,
    иначе — почта из карточки заказчика (её тоже пишет почта заявки или карточка предприятия)."""
    try:
        from utils import zayavka_queue as zq, zayavka_store as store
        if key.startswith('t'):
            _, meta = zq.for_track(key[1:])
        else:
            meta = store.load(key) or {}
            if not meta and doc.get('track_id'):
                _, meta = zq.for_track(doc['track_id'])
        if (meta or {}).get('mail_reply_to'):
            return meta['mail_reply_to']
    except Exception:
        pass
    return bank_store.client(doc.get('inn')).get('email')


from handlers.admin.bank_sel import driver_files  # noqa: E402,F401  (8.12: файлы водителя — рядом с выбором файлов)


async def mail(query: CallbackQuery, state: FSMContext):
    """«📧 Отправить заказчику» → что отправить (Счёт / Акт / Документы водителя / Всё сразу) — handlers/admin/bank_choose.py."""
    from handlers.admin.bank_choose import screen
    await screen(query.message, query.data[len('bkm_'):], state)


async def mail_to(query: CallbackQuery, state: FSMContext):
    from utils import mailer
    _, kind, key = query.data.split('_', 2)
    doc = await run(bank_bill_view.doc_for, key)
    await query.message.edit_reply_markup(reply_markup=None)
    await state.update_data(bk_key=key)
    if kind == 'c':
        await _send_mail(query.message, key, address_for(key, doc), state)
    elif kind == 'm':
        await _send_mail(query.message, key, mailer.settings()[1], state, mine=True)
    elif kind == 't':
        await _to_chat(query.message, key, state)
    else:
        await state.set_state('bk_mail')
        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
        await query.message.answer(f'Напишите почту {doc.get("name", "заказчика")} — запомню на следующий раз.',
                                   reply_markup=InlineKeyboardMarkup().add(
                                       InlineKeyboardButton(text='↩️ Отмена', callback_data='bkm_x')))


async def got_mail(message: Message, state: FSMContext):
    address = (message.text or '').strip()
    if address.lower() in ('отмена', 'назад', 'стоп'):
        await state.reset_state(with_data=False)
        await message.answer('Хорошо, не отправляю.')
        return
    if '@' not in address or ' ' in address:
        await message.answer('Не похоже на почту. Напишите ещё раз, например buh@company.ru, или «отмена».')
        return
    key = (await state.get_data())['bk_key']
    bank_store.save_client((await run(bank_bill_view.doc_for, key)).get('inn'), email=address)
    await state.reset_state(with_data=False)
    await _send_mail(message, key, address, state)


async def _send_mail(message, key, address, state=None, mine=False):
    """25.11: есть ящик buh@armada.sx (SMTP_*) — письмо от него с PDF из банка; нет — как раньше, через банк.
    26.11: письмо «Документы по заказу» по образцу Евгения (utils/doc_letter.py) + сканы ТрН, если приложены."""
    from utils import mailer, tochka
    from utils import armada_email
    if not mine and armada_email.blocked(address):  # 17.12: почта заказчику отключена в карточке контрагента АРМАДЫ
        await message.answer('🔕 Письма заказчику отключены в АРМАДЕ (карточка контрагента).')
        return
    doc, code = await run(bank_bill_view.doc_for, key), bank_store.load('state').get('code')
    data = (await state.get_data()) if state else {}
    from handlers.admin.bank_sel import items, chosen
    its = items(doc, driver_files(doc), data.get('bkm_scans', {}).get(key, []))
    sel = chosen(data, key, [i for i, _ in its])  # 8.12: что отметили галочками
    if not sel:
        await message.answer('Ничего не выбрано — нажмите «Счёт», «Акт» или «Документы водителя».')
        return
    scans = [p for p in (i for i, _ in its) if p not in ('bill', 'act') and p in sel]
    try:
        if mailer.enabled():
            files = []
            for k, title in (('bill', 'Счёт'), ('act', 'Акт')):
                if doc.get(k) and k in sel:
                    content = await run(tochka.pdf, k, code, doc[k])
                    from utils import pdf_brand  # подпись/печать/логотип, если загружены (иначе PDF как есть)
                    content = await run(pdf_brand.apply, content, k)
                    files.append((f'{title} №{doc.get("bill_no", "")} {company.get("file_name")}.pdf', content))
            for i, path in enumerate(scans, 1):
                import os
                ext = os.path.splitext(path)[1] or '.jpg'
                files.append((f'ТрН №{doc.get("bill_no", "")} стр.{i}{ext}', open(path, 'rb').read()))
            from utils import doc_letter, mail_sign
            from utils.bank_docs import gather
            try:
                info = await run(gather, key)
            except Exception:
                info = {}
            subject, intro, items, outro = doc_letter.build(info, doc, len(scans))
            body = mail_sign.add(doc_letter.plain(intro, items, outro))
            mid = await run(mailer.send, address, subject, body, files, '', (intro, items, outro))
            sent = bank_store.load('mail_sent')  # 25.11: узнать ответ заказчика на это письмо
            sent[mid] = {'key': key, 'subject': subject, 'to': address}
            bank_store.save('mail_sent', sent)
            sender = mailer.settings()[1]
        else:
            for k in ('bill', 'act'):
                if doc.get(k):
                    await run(tochka.email, k, code, doc[k], address)
            sender = 'банк Точка'
    except Exception as e:
        await message.answer(f'❌ Не отправилось: {str(e)[:200]}')
        return
    # 17.12 (Евгений): если счёт/акт ушли на почту — это уже отправленные документы (F в календаре).
    # Раньше письмо писали только в O (сканы), F оставался пустым — календарь показывал «не отправлены».
    try:
        if not mine and any(k in sel for k in ('bill', 'act')) and not doc.get('docs_sent'):
            import datetime
            from utils import pay_cal
            pay_cal.mark(key, 'sent', datetime.date.today().isoformat())
    except Exception:
        logging.exception('Календарь: отметка об отправке документов по почте, счёт %s', key)
    if state and not mine:
        data = (await state.get_data()).get('bkm_scans', {})
        data.pop(key, None)
        await state.update_data(bkm_scans=data)
    if not mine:  # 1.12: а в столбец O «Сканы/фото по почте» — что и куда ушло (F не трогаем)
        import datetime
        from gs import pay_calendar
        from utils import pay_cal
        what = 'счёт и акт' if doc.get('act') and doc.get('bill') else 'акт' if doc.get('act') else 'счёт'
        try:  # 16.12 (аудит): строка по verified_row (cal_row мог съехать) и дописываем к O, не затирая прежнее
            row = pay_cal.verified_row(key, doc)
            if row:
                pay_calendar.add_scans_row(row, f'{datetime.date.today():%d.%m.%Y} {what} → {address}')
        except Exception:
            pass
    await message.answer(f'📧 Отправлено на {address} (от {sender})')


async def _to_chat(message, key, state):
    """29.11 (Евгений: «отправку документов в различные мессенджеры»): PDF счёта/акта (с подписью и печатью) и
    сканы — файлами сюда, в чат; дальше «Переслать» → WhatsApp, Telegram, Viber… (как удобно на телефоне)."""
    import os
    from aiogram.types import InputFile
    from utils import pdf_brand, tochka
    doc, code = await run(bank_bill_view.doc_for, key), bank_store.load('state').get('code')
    sent = 0
    try:
        data = (await state.get_data()) if state else {}
        from handlers.admin.bank_sel import items, chosen
        its = items(doc, driver_files(doc), data.get('bkm_scans', {}).get(key, []))
        sel = chosen(data, key, [i for i, _ in its])  # 8.12: что отметили галочками
        for k, title in (('bill', 'Счёт'), ('act', 'Акт')):
            if doc.get(k) and k in sel:
                content = await run(pdf_brand.apply, await run(tochka.pdf, k, code, doc[k]), k)
                import io
                await message.answer_document(InputFile(io.BytesIO(content), filename=f'{title} №{doc.get("bill_no", "")} {company.get("file_name")}.pdf'))
                sent += 1
        for path in [p for p in (i for i, _ in its) if p not in ('bill', 'act') and p in sel]:
            await message.answer_document(InputFile(path, filename=os.path.basename(path)))
            sent += 1
    except Exception as e:
        await message.answer(f'❌ Не получилось: {str(e)[:200]}')
        return
    await message.answer(f'📲 {sent} файл(а) выше. Нажмите на файл → «Переслать» (или «Поделиться») → нужный мессенджер.'
                         if sent else 'Документов по этому счёту нет.')


async def cancel_mail(query: CallbackQuery, state: FSMContext):
    await state.reset_state(with_data=False)
    from utils.back_btn import remove  # 8.12: вопрос исчезает, а не остаётся без кнопок
    await remove(query)


def register_bank_mail(dp: Dispatcher):
    from handlers.admin.bank_choose import register_bank_choose  # 9.12
    register_bank_choose(dp)
    dp.register_callback_query_handler(cancel_mail, lambda c: c.data == 'bkm_x', state='*')
    dp.register_callback_query_handler(mail, lambda c: c.data.startswith('bkm_'), state='*')
    dp.register_callback_query_handler(mail_to, lambda c: c.data.startswith('bkmto_'), state='*')
    dp.register_message_handler(got_mail, state='bk_mail')
