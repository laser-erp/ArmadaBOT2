"""Карточка заказа — все действия в одном месте (11.12: Евгений — «все кнопки по завершённому заказу и убирать
уже сделанные, иначе приходится искать в разных местах»). Вынесено из orders_list.py (файл > 200 строк).
Сделанные шаги: ✔ в тексте, кнопки — только на несделанное."""
import datetime

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from utils.busy import run

STATUS = {'active': 'в пути', 'unpay': 'закрыт, не рассчитан', 'payment': 'рассчитан'}


def _btn(t, d):
    return InlineKeyboardButton(text=t, callback_data=d)


from handlers.admin.order_marks_ui import mark, mark_of  # 11.12: отметки ЭДО/ЭТрН вынесены


def paper(tid):
    """Конверт с оригиналами: '' — нет или не нужен, 'ready' — оформлен (надо сдать), 'handed' — сдан/есть статус."""
    try:
        from utils import bank_store, pochta_otpravka as po
        if not po.ready():
            return ''
        let = po.letter(f'armada-{tid}') or {}
        if not (let.get('id') or let.get('track') or let.get('tids')):
            return ''  # 11.12: письмо есть, даже если в записи нет id — смотрим по треку
        track = str(let.get('track') or '')
        if let.get('handed') or (track and (bank_store.load('post_status') or {}).get(track)):
            return 'handed'
        return 'ready'
    except Exception:
        return ''


def who(track):
    """Заказчик заказа — по заявке, иначе из таблицы (то же, что в списке)."""
    from utils import zayavka_queue as zq
    from handlers.admin.orders_list import _who
    return _who(track)


def _route(track):
    """2.12: полный маршрут из заявки (загрузка → выгрузка), иначе как записан в заказе."""
    try:
        from utils import order_info
        return order_info.route(order_info.fields_for(track.id)) or track.track or '—'
    except Exception:
        return track.track or '—'


def marks(track, doc, st, paper=''):
    """11.12: что по заказу уже сделано — ✔ и • прямо в карточке, кнопки остаются только на несделанное."""
    out = ['✔ рассчитан' if track.status == 'payment' else '• рассчитать']
    if st['cash']:
        out.append('✔ наличные (счёт не нужен)')
    else:
        out.append('✔ счёт' if doc.get('bill') else '• счёт')
        out.append('✔ акт' if doc.get('act') else '• акт')
    if mark_of(track.id, 'edo'):
        out.append('✔ счёт и акт — ЭДО')
    else:
        out.append('✔ отправлены на e-mail' if st['scans'] else '• отправить на e-mail')
    # 11.12: пока подпись не поставлена — статус так и пишется: «не подписана»
    out.append('✔ ЭТрН подписана' if mark_of(track.id, 'etrn_ok') else '• ЭТрН не подписана')
    if paper:  # 11.12: бумажные оригиналы — отдельный шаг (Почта России), не путать с e-mail
        out.append('✔ оригиналы сданы' if paper == 'handed' else '• оригиналы подготовлены')
        if st['sent'] or paper == 'handed':
            out.append('✔ получены' if st['got'] else '• получены')

    if st['paid']:
        out.append('✔ оплачено ' + str(st['paid']))
    else:
        out.append('• оплата')
    return 'Шаги: ' + ' · '.join(out)


def card_text(track, who):
    from utils import bank_docs, bank_store
    from utils import pochta_otpravka as po, trip_state
    doc = bank_store.load('docs').get(bank_docs.key_for(track_id=track.id), {})
    let = po.letter(f'armada-{track.id}') if po.ready() else {}
    st = trip_state.state(track.id)
    rows = [f'📦 Заказ №{track.id} · {track.time or ""} · {STATUS.get(track.status, track.status or "")}',
            f'Заказчик: {who or "—"}', f'Маршрут: {_route(track)}', marks(track, doc, st, paper(track.id))]
    try:  # 11.12: как этот заказчик привык получать документы
        from utils import channels
        ch = channels.get(client_key(track.id))
        if ch:
            rows.append(f'Канал документов: {channels.word(ch)}')
    except Exception:
        pass
    try:  # 7.12: логист из подписи письма с заявкой
        from utils import zayavka_queue as zq
        c = (zq.for_track(track.id)[1] or {}).get('mail_contact')
        if c:
            rows.append(f'Логист: {c}')
    except Exception:
        pass
    tail = trip_state.lines(st, doc, let)  # 2.12: наличные, трек с чека
    try:  # 15.12: факт разгрузки (для ЭТрН) — прибытие, постановка, убытие, состояние груза, замечания
        from utils import unload_text as ut
        tail.append(ut.admin_block(track.id))
    except Exception:
        pass
    return '\n'.join(rows + tail)


def client_key(tid):
    """Чем запоминать канал: ИНН заказчика из заявки, иначе номер заказа."""
    try:
        from utils import zayavka_queue as zq
        f = (zq.for_track(tid)[1] or {}).get('fields') or {}
        return str(f.get('inn') or '') or f'#{tid}'
    except Exception:
        return f'#{tid}'


def keys(track, key, doc, st, zid, signed, trk='', trk_sent=False, paper='', channel=''):
    """Кнопки — только на несделанные шаги (11.12: «убирать уже сделанные»)."""
    m = InlineKeyboardMarkup(row_width=2)
    if track.status == 'unpay':
        m.row(_btn(f'💰 Рассчитать заказ №{track.id}', f'conorder_{track.id}'))
    if not st['cash']:
        if not doc.get('bill') and not doc.get('act'):
            m.row(_btn('🧾 + 📄 Счёт и акт', f'bk_2_{key}'))
        else:
            if not doc.get('bill'):
                m.insert(_btn('🧾 Счёт', f'bk_b_{key}'))
            if not doc.get('act'):
                m.insert(_btn('📄 Акт', f'bk_a_{key}'))
    if (doc.get('bill') or doc.get('act')) and not (st['sent'] or st['scans']):
        m.row(_btn('📤 Отправить заказчику на e-mail', f'bkm_{key}'))  # письмо со счётом и актом
    if (doc.get('bill') or doc.get('act')) and not mark_of(track.id, 'edo'):
        m.row(_btn(('✅ Счёт и акт по ЭДО' if channel == 'edo' else '✅ Счёт и акт — отправить по ЭДО'),
                   f'oed_{track.id}'))  # 11.12: ЭДО = оригиналы; привычный канал — первым
    if not mark_of(track.id, 'etrn_ok'):
        # 11.12: ЭТрН оформляет грузоотправитель перед рейсом — нам важно только «подписана или нет»
        m.row(_btn('✅ ЭТрН подписана', f'oeo_{track.id}'))
    # 16.12 (аудит): в callback — какое именно действие (иначе при F в календаре и пустом docs «получены»
    # открывало «Когда отправили?» и перезаписывало F)
    if paper and not st['sent']:
        m.row(_btn('📮 Документы отправлены', f'bkp_k_{key}~sent'))  # 11.12: дата отправки бумаг (столбец F)
    elif paper and st['sent'] and not st['got']:
        m.row(_btn('📬 Документы получены', f'bkp_k_{key}~got'))  # 11.12: дата получения (G) — от неё срок оплаты
    if zid and not signed:
        m.row(_btn('✍️ Подписать заявку', 'zv_sign'))
    if trk and not trk_sent:  # 11.12: трек есть, заказчику не отправлен — кнопка в карточке (вопрос из чата теряется)
        m.row(_btn('📧 Отправить трек заказчику', f'tkq_{track.id}'))
    if paper == 'ready':  # 11.12: конверт оформлен — сдать на почте
        m.row(_btn('📮 Сдать отправление на почту', f'plh_{track.id}'))

    if doc.get('bill') and not st['paid']:  # 11.12: проверить оплату, не выходя из карточки
        m.row(_btn('💳 Проверить оплату', 'bk_check'))
    try:  # 15.12: факт разгрузки полностью (замечания не обрезаны) — отдельным экраном
        from utils import unload_facts as uf
        if uf.has_facts(track.id):
            m.row(_btn('🚚 Факт разгрузки', f'urf_{track.id}'))
    except Exception:
        pass
    m.row(_btn('🖨 Печать пакетом', f'prn_{track.id}'), _btn('📮 Письмо с оригиналами', f'pl_{track.id}'))
    m.row(_btn('📝 Изменить заказ', f'update_track_{track.id}'))
    from handlers.admin.orders_ahead import BACK
    m.add(_btn(BACK, 'orders_back'))
    if zid and not signed:  # 11.12: кнопке подписи нужен номер заявки (middlewares/zv_tag)
        from middlewares.zv_tag import tag
        tag(m, zid)
    return m


async def show_card(message, db, tid, edit=False):
    """11.12: все действия по заказу — в одной карточке; сделанные шаги кнопок не дают."""
    from utils import bank_docs, bank_store, trip_state
    from utils import zayavka_queue as zq
    from utils.db_query import get_all_tracks_by_id
    track = await get_all_tracks_by_id(db, int(tid))
    if not track:
        await message.answer(f'Заказ №{tid} не нашёл.')
        return
    name = await run(who, track)
    key = await run(bank_docs.key_for, None, track.id)
    doc = bank_store.load('docs').get(key, {})
    st = await run(trip_state.state, track.id)
    zid, meta = zq.for_track(track.id)
    signed = bool(meta.get('signed')) if zid else True
    paper_state = await run(paper, track.id)
    channel = ''  # 11.12: привычный канал отправки документов у этого заказчика
    try:
        from utils import channels
        channel = channels.get(client_key(track.id))
    except Exception:
        pass
    trk, trk_sent = '', True
    try:  # 11.12: трек письма — из «Почты» или календаря; отправлен ли — из track_offer и столбца «Заказчику по e-mail»
        from handlers.admin.track_send import _track
        trk = await run(_track, track.id)
        offered = (bank_store.load('track_offer') or {}).get(trk)
        trk_sent = offered == 'sent' or bool(st['scans'])
    except Exception:
        pass
    from handlers.admin.orders_ahead import edit_or_answer
    await edit_or_answer(message, await run(card_text, track, name),
                         keys(track, key, doc, st, zid, signed, trk, trk_sent, paper_state, channel), edit)
