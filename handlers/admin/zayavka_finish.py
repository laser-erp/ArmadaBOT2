"""📄 Заявка → сохранить и спросить водителя; заказ уже идёт/закрыт — привязать (вынесено из zayavka.py 1.12 без изменений)."""
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, InlineKeyboardMarkup

from utils import zayavka_store as store
from utils.busy import run


async def finish(message: Message, state: FSMContext, db, zid, src, text, how, fields):
    """Это заявка — сохранить и спросить водителя (вынесено 30.11 для «📄 Это заявка» из doc_intake)."""
    from utils.zayavka_read import _missing
    lost = _missing(fields)
    if lost:  # 30.11: журнал для Claude — какие пункты заявки не нашлись
        from utils.learn_log import note
        note('Заявка: не нашёл ' + ', '.join(lost), (text or '')[:1200], [src])
    from utils import bank_store  # 30.11: заказчик — по ИНН (название из заявки → ИНН)
    bank_store.remember_name(fields.get('customer'), fields.get('inn'))
    from utils.zayavka_req import remember  # 30.11: реквизиты и почтовый адрес из заявки — в карточку заказчика
    await run(remember, text, fields)
    from utils.zayavka_req import enrich as _fns_enrich  # 14.12: недостающее о заказчике — из ФНС (как «Загрузить» в АРМАДЕ)
    got_fns = await run(_fns_enrich, fields.get('inn'))
    if got_fns:
        await message.answer('🏢 Из ФНС подтянул заказчику: ' + ', '.join(got_fns) + '.')
    fields['date'] = fields['date'].strftime('%d.%m.%Y') if fields.get('date') else ''
    from utils import zayavka_history  # 16.12: контакты/адреса/ставка — из прошлой заявки этого же заказчика
    fields, cached = zayavka_history.fill(fields, zid)
    if cached:
        await message.answer(zayavka_history.note(cached))
    from utils.zayavka_resend import digest
    meta = store.save(zid, src=src, src_hash=digest(src), how=how, text=text, fields=fields, extra=[])
    try:  # 21.12: новая заявка сама создаёт/заменяет черновик заказа в АРМАДЕ
        from utils import armada_sync
        armada_sync.push_request_draft_bg(zid)
    except Exception:
        import logging
        logging.exception('АРМАДА: черновик новой заявки %s', zid)
    await state.reset_state(with_data=False)
    await state.update_data(zv=zid)
    from utils.zayavka_glue import glue  # 1.12: заказ по этой заявке уже идёт/закрыт — привязать, водителя не спрашивать
    glued = await glue(message.bot, zid, meta)
    if glued:
        from middlewares.zv_tag import tag
        from handlers.admin.zayavka import summary, _btn
        m = InlineKeyboardMarkup(row_width=2).row(_btn('✍️ Подписать заявку', 'zv_sign'), _btn('🧾 Счёт / акт', 'bk_z'))
        from handlers.admin.post_addr import add  # 1.12: в карточку этого заказа — ✉️ запросить почтовый адрес
        add(m, (meta.get('fields') or {}).get('inn'), store.load(zid).get('track_id') or '')
        await message.answer(summary(store.load(zid)) + '\n\n' + glued, reply_markup=tag(m, zid))
        return
    from handlers.admin.zayavka import ask_rider
    await ask_rider(message, meta, db, zid)
