"""📮 Оформить письмо с оригиналами через «Почта Бизнес» (Евгений 1.12). /pismo [№заказа] или кнопка после
«📤 Документы заказчику»: кому и куда — из заявки заказа и почтового адреса заказчика («Заказчики»); после «✅» бот
создаёт заказное письмо (без описи), партию (трек сразу), присылает PDF (конверт), пишет в «Платёжный календарь»
дату отправки и трек. Ключи — /pochta_otpravka: токен, логин, пароль (сообщения удаляются, хранятся на сервере)."""
import logging

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, InputFile, Message

import config
from utils.busy import busy, run

OPS = '194355'  # ОПС с чеков Евгения (ул. Композиторов) — место приёма по умолчанию


def _btn(t, d):
    return InlineKeyboardButton(text=t, callback_data=d)


def who(tid):
    """(название, ИНН, почтовый адрес) получателя оригиналов по заказу."""
    from utils import bank_store, zayavka_queue as zq
    from utils.zayavka_req import from_zayavki
    f = (zq.for_track(tid)[1] or {}).get('fields') or {}
    inn = f.get('inn') or ''
    return zq.customer_name(f), inn, (from_zayavki(inn) if inn else '') or bank_store.client(inn).get('post_address', '')


async def offer(message, tid):
    from utils import pochta_otpravka as po
    name, inn, addr = await run(who, tid)
    if not po.ready():
        await message.answer('Для оформления писем нужны ключи «Почта Бизнес» — отправьте /pochta_otpravka.')
        return
    if not addr:
        from handlers.admin.post_addr import button
        await message.answer(f'У «{name or "заказчика"}» нет почтового адреса для оригиналов.',
                             reply_markup=InlineKeyboardMarkup().add(button(inn, tid)) if inn else None)
        return
    try:  # 1.12 (Евгений: «Большая Пушкарская — это не весь адрес»): показать адрес, как его поняла Почта
        a = await run(po.normalize, addr)
        add = po.extra(addr, a)  # чего Почта не взяла — бот допишет из адреса «Заказчиков»
        post = f'\nНа конверте будет: {po.pretty({**a, **add})}' + (
            f'\n(Почта сама не распознала {", ".join({"letter": "литеру", "room": "помещение", "corpus": "корпус"}[k] for k in add)} — '
            'дописал из адреса заказчика.)' if add else '')
    except Exception as e:
        post = f'\n⚠️ Почта не признала адрес: {str(e)[:200]}'
    try:  # 1.12: у заказчика ещё заказы без отправленных оригиналов — одним письмом
        from utils.pochta_group import siblings
        more = await run(siblings, tid, name)
    except Exception:
        logging.exception('Письмо: другие заказы заказчика')
        more = []
    m = InlineKeyboardMarkup(row_width=1)
    from handlers.admin.letter_envelope import opened_for, add_button, note  # 7.12: конверт заказчика, ещё не сданный
    opened, doc = await opened_for(tid, inn)
    if opened:  # 8.12 («кнопки положить в тот же конверт не было»): конверт ещё у вас — главное действие «положить в него»,
        m.add(add_button(opened, doc))  # а новое письмо — отдельной, менее заметной кнопкой
        m.add(_btn('Всё равно оформить новое письмо', f'plok_{tid}'))
    elif more:
        ids = '-'.join([str(tid)] + more)
        nums = ', '.join(f'№{x}' for x in [str(tid)] + more)
        m.add(_btn(f'✅ Одним письмом ({nums})', f'plok_{ids}'), _btn(f'📋 Одним письмом с описью ({nums})', f'plin_{ids}'),
              _btn(f'Только №{tid}', f'plok_{tid}'))
    else:
        m.add(_btn('✅ Оформить', f'plok_{tid}'), _btn('📋 Оформить с описью', f'plin_{tid}'))
    m.add(_btn('🚫 Отмена', 'pl_x'))
    from utils.post_cost import balance  # 8.12: остаток — ячейка «Платёжного календаря»; не хватает на письмо — предупреждаем
    bal = await run(balance)
    bal_text = '' if bal is None else (f'\n💰 Баланс Почты: {bal:,.0f} ₽'.replace(',', ' ') + (' ⚠️ может не хватить на письмо — пополните «Почта Бизнес»' if bal < 131 else ''))
    await message.answer(f'📮 Заказное письмо (заказ №{tid}):\nКому: {name}\nАдрес из «Заказчиков»: {addr}{post}'
                         + (f'\n\nУ заказчика ещё не отправлены оригиналы: {", ".join("№" + x for x in more)} — можно одним письмом.'
                            if more else '')
                         + (note(opened) if opened else '') + bal_text + '\n\nОформить в «Почта Бизнес»?', reply_markup=m)


async def pismo_cmd(message: Message):
    tid = (message.get_args() or '').strip().lstrip('№')
    if not tid.isdigit():
        await message.answer('Напишите номер заказа: /pismo 17')
        return
    await offer(message, tid)


async def pismo_btn(query: CallbackQuery):
    await offer(query.message, query.data[len('pl_'):])


async def make(query: CallbackQuery):
    from utils import pochta_otpravka as po
    tids = query.data[5:].split('-')  # plok_ — без описи, plin_ — с описью; «16-18» — несколько заказов одним письмом
    tid = tids[0]
    inventory = po.DOCS if query.data.startswith('plin_') else ()
    await query.message.edit_reply_markup(reply_markup=None)
    name, _, addr = await run(who, tid)
    try:
        async with busy(query.message, 'Оформляю письмо в «Почта Бизнес»…'):
            res = await run(po.create_letter, name, addr, 'armada-' + '-'.join(tids), None, inventory)
        for t in tids:  # каждый заказ письма помнит письмо и соседей — для /konvert и /pechat
            po.remember(f'armada-{t}', id=res['id'], track=res['track'], batch=res['batch'], tids=tids)
    except Exception as e:
        logging.exception('Почта Бизнес: письмо по заказу %s', tid)
        await query.message.answer(f'❌ Не оформилось: {str(e)[:400]}')
        return
    from utils.pochta_group import mark
    rows = await run(mark, tids, res['track'])
    row = ', '.join(map(str, rows))
    from utils.post_cost import put_costs  # 8.12: стоимость письма → столбец «Почта, ₽» календаря (баланс — формула в O5)
    try:
        booked = await run(put_costs, rows, res)
    except Exception:
        logging.exception('Почта: стоимость письма не записали')
        booked = 0
    await _send_pdf(query.message, tid, res, inventory)
    from aiogram.types import InlineKeyboardMarkup as _M
    from handlers.admin.letter_envelope import handed_button
    from handlers.admin.print_pack import button as _prn  # 1.12: всё на печать одним файлом
    from handlers.admin.f103_btn import button as f103_button
    await query.message.answer(f'✅ Письмо оформлено: трек {res["track"] or "—"}, партия {res["batch"] or "—"}.'
                               + (f'\nВ «Платёжный календарь» записал отправку и трек (строка {row}).' if row else '')
                               + ('\nЭлектронная Ф103 отправлена в отделение.' if res.get('f103') else
                                  '\nФ103 для приёма не нужна; если оператор попросит — кнопка «📄 Ф103» ниже.')
                               + (f'\nОплата: {res.get("pay")}' if res.get('pay') else '')
                               + (f'\n💰 Стоимость {res["cost"]:g} ₽ записана в «Платёжный календарь» (столбец «Почта, ₽»).'.replace('.', ',', 1) if booked else '')
                               + ''.join(f'\n⚠️ Почта не приняла способ оплаты — {r}' for r in res.get('refused') or [])
                               + ''.join(f'\n⚠️ {e}' for e in res.get('errors') or [])
                               + '\nСдайте письмо в отделение — оно уже в системе Почты.',
                               reply_markup=_M().add(_prn(tid)).add(f103_button(tid)).add(handed_button(tids)))


async def _send_pdf(message, tid, res, inventory=()):
    # 8.12: Ф103 и документы партии не присылаем сами (оператор ни разу не просил) — кнопка «📄 Ф103», handlers/admin/f103_btn
    if res.get('pdf'):
        import io
        await message.answer_document(InputFile(io.BytesIO(res['pdf']), filename=f'pismo-{tid}.pdf'),
                                      caption='Конверт' + (' и опись' if inventory else '') + ' — распечатайте и вложите документы.')


async def konvert_cmd(message: Message):
    """/konvert 16 — ещё раз скачать конверт и отправить Ф103 по уже оформленному письму."""
    from utils import pochta_otpravka as po
    tid = (message.get_args() or '').strip().lstrip('№')
    let = po.letter(f'armada-{tid}')
    if not let.get('id'):
        await message.answer(f'Письмо по заказу №{tid} бот не оформлял (или оформлено до 1.12 21:50). Найдите его в «Почта Бизнес».')
        return
    res = await run(po.finish, let['id'], let.get('batch'))
    await _send_pdf(message, tid, res)
    await message.answer(f'Заказ №{tid}, трек {let.get("track") or "—"}:'
                         + (' Ф103 отправлена в отделение.' if res.get('f103') else
                            ' Ф103 для приёма не нужна — кнопка «📄 Ф103», если оператор попросит.' if res.get('f103pdf') else '')
                         + ''.join(f'\n⚠️ {e}' for e in res.get('errors') or []) + ('' if res.get('pdf') or res.get('errors') else ' готово.'),
                         reply_markup=InlineKeyboardMarkup().add(__import__('handlers.admin.print_pack').admin.print_pack.button(tid)).add(__import__('handlers.admin.f103_btn').admin.f103_btn.button(tid)))


async def cancel(query: CallbackQuery):
    from utils.back_btn import remove  # 8.12: «🚫 Отмена» — сообщение об оформлении письма исчезает
    await remove(query)


STEPS = [('token', 'Токен «Почта Бизнес»: Настройки → Интеграция → «API Почта Бизнес» → «Токен авторизации» (лучше после '
                   '«Изменить токен»). Пришлите сюда — сообщение сразу удалю.'),
         ('login', 'Логин (e-mail), которым входите в «Почта Бизнес».'),
         ('password', 'Пароль от «Почта Бизнес». Сообщение сразу удалю, пароль — только на сервере.')]


async def keys_cmd(message: Message, state: FSMContext):
    await state.set_state('po_keys')
    await state.update_data(po_step=0)
    await message.answer('🔐 ' + STEPS[0][1])


async def keys_got(message: Message, state: FSMContext):
    from utils import pochta_otpravka as po
    step = (await state.get_data()).get('po_step', 0)
    value = (message.text or '').strip()
    try:
        await message.delete()
    except Exception:
        pass
    po.save(**{STEPS[step][0]: value})
    if step + 1 < len(STEPS):
        await state.update_data(po_step=step + 1)
        await message.answer('Принял, сообщение удалил. ' + STEPS[step + 1][1])
        return
    await state.reset_state(with_data=False)
    if not po.load().get('ops'):
        po.save(ops=OPS)
    try:
        await run(po.normalize, '191002, Санкт-Петербург, наб. реки Фонтанки, д. 90, к. 8')
        await message.answer('✅ Ключи «Почта Бизнес» сохранил на сервере, Почта их приняла (проверил адрес «Ракеты»).\n'
                             f'Место приёма — ОПС {po.load().get("ops")}. Оформить письмо: /pismo <№ заказа>.')
    except Exception as e:
        await message.answer(f'⚠️ Ключи сохранил, но Почта не приняла запрос: {str(e)[:300]}\nПроверьте и пришлите заново: /pochta_otpravka')


def register_pochta_letter(dp: Dispatcher):
    admin = lambda x: x.from_user.id in config.admin  # noqa: E731
    dp.register_message_handler(pismo_cmd, admin, commands=['pismo'], state='*')
    dp.register_message_handler(konvert_cmd, admin, commands=['konvert'], state='*')
    dp.register_message_handler(keys_cmd, admin, commands=['pochta_otpravka'], state='*')
    dp.register_message_handler(keys_got, state='po_keys')
    dp.register_callback_query_handler(make, lambda c: admin(c) and c.data.startswith(('plok_', 'plin_')), state='*')
    dp.register_callback_query_handler(cancel, lambda c: c.data == 'pl_x', state='*')
    from handlers.admin.letter_envelope import register_envelope
    register_envelope(dp, admin)
    dp.register_callback_query_handler(pismo_btn, lambda c: admin(c) and c.data.startswith('pl_') and c.data != 'pl_x',
                                       state='*')
