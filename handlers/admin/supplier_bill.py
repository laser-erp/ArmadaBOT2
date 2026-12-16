"""Кнопки счёта поставщика (Евгений 7.12): «🏦 Платёжка на подпись» — черновик ПП в интернет-банке Точки (подписывает
Евгений в банке, бот деньги не отправляет), «✅ Оплачено», «🚫 Не платить»; реквизитов нет — пришлите счёт/реквизиты.
Напоминание о сроке — supplier_due_job (каждый день 10:13). /tochka_token — новый ключ Точки (сообщение удаляется)."""
import logging

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
from utils import funds, supplier_bills as sb
from utils.busy import run

NO_RIGHT = ('⛔ Банк не дал создать платёжку: у ключа API нет разрешения «Создание платежей на подпись» '
            '(CreatePaymentForSign). В интернет-банке Точки: «Интеграции и API» → выпустить новый ключ с этим '
            'разрешением → прислать мне командой /tochka_token.')


def _b(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def markup(bid):
    return InlineKeyboardMarkup(row_width=2).add(_b('🏦 Платёжка на подпись', f'sb_pp_{bid}')).row(
        _b('✅ Оплачено', f'sb_paid_{bid}'), _b('🚫 Не платить', f'sb_skip_{bid}'))


async def send_invoice_files(message, rec, bid=''):
    """16.12 (Евгений: «где счёт прикреплённый файлом для просмотра?»): прикрепляем сам счёт (PDF/фото)
    к «Платёжке на подпись» — видно, за что платим (назначение, НДС, договор)."""
    import os
    from aiogram.types import InputFile
    for f in (rec.get('files') or [])[:3]:
        path = (f or {}).get('path') or ''
        if not path or not os.path.exists(path):
            continue
        name = (f or {}).get('name') or 'счёт.pdf'
        cap = (f'🧾 Счёт № {rec["no"]}' if rec.get('no') else '🧾 Счёт поставщика') + (f' — {rec["who"]}' if rec.get('who') else '')
        try:
            await message.answer_document(InputFile(path, filename=name), caption=cap[:200])
        except Exception:
            logging.exception('Счёт %s: файл счёта в чат', bid)


async def pp(query: CallbackQuery, state: FSMContext):
    bid = query.data.split('_')[-1]
    rec = sb.get(bid)
    try:
        await query.answer()
    except Exception:
        pass
    if not rec:
        await query.message.answer('Счёт не нашёл.')
        return
    # 16.12 (аудит): платёжка уже создана (to_sign с request_id) — не создаём вторую, показываем ссылку на подпись
    if rec.get('status') == 'to_sign' and rec.get('request_id'):
        m = InlineKeyboardMarkup(row_width=2).row(_b('🆕 Новая платёжка', f'sb_ppn_{bid}'), _b('✅ Оплачено', f'sb_paid_{bid}'))
        await query.message.answer(
            f'🏦 Платёжка по счёту №{rec.get("no") or bid} уже создана и ждёт подписи в банке'
            + (f':\n{rec.get("url")}' if rec.get('url') else ' (раздел «Платежи» → «На подпись»).')
            + '\nКогда деньги уйдут — бот увидит списание в выписке и отметит счёт оплаченным сам. '
              'Если платёжку нужно создать заново — «🆕 Новая платёжка».', reply_markup=m)
        return
    await send_invoice_files(query.message, rec, bid)  # 16.12: сначала сам счёт файлом — для просмотра
    lack = sb.missing(rec)
    if lack:
        await state.update_data(sb=bid)
        await state.set_state('sb_req')
        await query.message.answer(f'Для платёжки не хватает: {", ".join(lack)}.\nПришлите счёт (PDF/фото) или '
                                   'реквизиты текстом: название, ИНН, КПП, р/с, БИК, к/с' + (', сумму' if 'сумма' in lack else '') + '.')
        return
    m = InlineKeyboardMarkup(row_width=2).row(_b('✅ Создать в банке', f'sb_go_{bid}'), _b('🚫 Отмена', 'pdk'))
    await query.message.answer(sb.preview(rec) + funds.line(rec), reply_markup=m)


async def got_req(message: Message, state: FSMContext):
    bid = (await state.get_data()).get('sb')
    text = message.text or message.caption or ''
    if message.document or message.photo:
        import os
        import tempfile
        from utils.zayavka_read import _read
        f = message.document or message.photo[-1]
        name = getattr(f, 'file_name', None) or 'scan.jpg'
        path = os.path.join(tempfile.mkdtemp(), name)
        await f.download(destination_file=path)
        text = (await run(_read, path))[0] + '\n' + text
    got = sb.parse(text)
    import re
    s = re.search(r'(?i)сумм\w*\D{0,10}(\d[\d\s]*[.,]?\d{0,2})', text)
    if s:
        got['sum'] = s.group(1).strip()
    rec = sb.put(bid, **got)
    sb.remember(bid)
    await state.reset_state(with_data=False)
    lack = sb.missing(rec)
    if lack:
        await message.answer(f'Всё ещё не хватает: {", ".join(lack)}. Нажмите «🏦 Платёжка на подпись» ещё раз.')
        return
    m = InlineKeyboardMarkup(row_width=2).row(_b('✅ Создать в банке', f'sb_go_{bid}'), _b('🚫 Отмена', 'pdk'))
    await message.answer(sb.preview(rec) + funds.line(rec), reply_markup=m)


async def go(query: CallbackQuery):
    from utils import tochka
    import requests
    bid = query.data.split('_')[-1]
    rec = sb.get(bid)
    await query.answer()
    fund, acc = funds.pick(rec)  # 10.12: платёжка с нужного фонда (налог/ЗП/услуги), а не всегда с основного
    try:
        if not acc:  # фонд не настроен в config — как раньше, с основного расчётного
            acc, _ = await run(tochka.account)
            fund = 'основной расчётный'
        rid, url = await run(tochka.for_sign, sb.body(rec, acc))
    except requests.HTTPError as e:
        code = e.response.status_code if e.response is not None else 0
        logging.warning('Точка: платёжка %s — %s %s', bid, code, (e.response.text if e.response is not None else '')[:300])
        await query.message.answer(NO_RIGHT if code in (401, 403) else f'Банк не принял платёжку ({code}): '
                                   f'{(e.response.text if e.response is not None else "")[:300]}')
        return
    except Exception as e:
        await query.message.answer(f'Не получилось создать платёжку: {type(e).__name__} {str(e)[:200]}')
        return
    sb.put(bid, status='to_sign', request_id=rid, url=url, fund=fund)
    await query.message.answer(f'🏦 Платёжка создана в интернет-банке Точки и ждёт вашей подписи'
                               + (f' (списание с фонда «{fund}»)' if fund else '')
                               + (f':\n{url}' if url else ' (раздел «Платежи» → «На подпись»).')
                               + '\nКогда деньги уйдут — бот увидит списание в выписке.')


async def ppn(query: CallbackQuery, state: FSMContext):
    """16.12: «🆕 Новая платёжка» — сбросить прежнюю (to_sign) и создать заново (pp)."""
    bid = query.data.split('_')[-1]
    sb.put(bid, status='open', request_id='', url='')
    await pp(query, state)


async def paid(query: CallbackQuery):
    bid = query.data.split('_')[-1]
    sb.put(bid, status='paid')
    await query.answer('Отметил: оплачено')
    await query.message.edit_reply_markup(reply_markup=None)
    await query.message.answer(f'✅ {sb.get(bid).get("who")}: отметил оплаченным, напоминать не буду.')


async def skip(query: CallbackQuery):
    bid = query.data.split('_')[-1]
    sb.put(bid, status='skip')
    await query.answer('Не платим')
    await query.message.edit_reply_markup(reply_markup=None)


async def supplier_due_job(bot):
    try:
        for bid, rec in await run(sb.due_soon):
            for a in config.admin:
                await bot.send_message(a, f'⏰ Срок оплаты {rec.get("due")}: {rec.get("who")}'
                                          + (f' — {rec["sum"]} ₽' if rec.get('sum') else '')
                                          + (' (платёжка ждёт подписи в банке)' if rec.get('status') == 'to_sign' else ''),
                                       reply_markup=markup(bid))
    except Exception:
        logging.exception('Счета поставщиков: напоминание')


def register_supplier_bill(dp: Dispatcher):
    admin = lambda c: c.from_user.id in config.admin  # noqa: E731
    dp.register_callback_query_handler(pp, lambda c: admin(c) and c.data.startswith('sb_pp_'), state='*')
    dp.register_callback_query_handler(go, lambda c: admin(c) and c.data.startswith('sb_go_'), state='*')
    dp.register_callback_query_handler(ppn, lambda c: admin(c) and c.data.startswith('sb_ppn_'), state='*')  # 16.12: пересоздать платёжку
    dp.register_callback_query_handler(paid, lambda c: admin(c) and c.data.startswith('sb_paid_'), state='*')
    dp.register_callback_query_handler(skip, lambda c: admin(c) and c.data.startswith('sb_skip_'), state='*')
    dp.register_message_handler(got_req, state='sb_req', content_types=['text', 'document', 'photo'])
    from handlers.admin.tochka_token_cmd import register_tochka_token
    register_tochka_token(dp)
