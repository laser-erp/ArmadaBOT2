"""Что уже сделано по заказу — из таблиц (Евгений 2.12: «с Ракетой за наличные — счёт и акт не выставляем,
ТТН и письмо отправили, трек есть», а карточка и «Печать» говорили, что ничего нет).
Основная таблица: O — с НДС, P — без НДС, Q — наличные/карта. Платёжный календарь (строка рейса по L):
E условие, F отправка документов, G получение, I дата оплаты, J статус, M трек, N Почта ₽, O фото по e-mail."""
from utils.cash_word import is_cash  # 3.12: «безналичный» — не наличные


def state(track_id):
    """→ {'cash', 'cond', 'sent', 'got', 'paid', 'status', 'track', 'scans'} (пустые строки, если нет)."""
    out = {k: '' for k in ('cond', 'sent', 'got', 'paid', 'status', 'track', 'scans', 'edo')}
    out['cash'] = False
    try:
        from gs.gs import find_id, _book
        from gs.sheets import main as sheet_main
        from gs import pay_calendar as pc
        row = find_id(str(track_id))
        r = sheet_main(_book()).row_values(row) + [''] * 26
        out['cash'] = bool(str(r[16]).strip()) and not str(r[14]).strip() and not str(r[15]).strip()
        rows = pc._ws().get_all_values()
        cal = pc.row_of_trip(rows, row)
        if cal:
            c = rows[cal - 1] + [''] * 16
            out.update(cond=c[4], sent=c[5], got=c[6], paid=c[8], status=c[9], track=c[12].lstrip("'"), scans=c[14])
            out['cash'] = out['cash'] or is_cash(c[4])
        try:
            from utils import order_marks
            out['edo'] = order_marks.get(str(track_id), 'edo') or ''
        except Exception:
            pass
    except Exception:
        pass
    return out


def lines(st, doc, let):
    """Строки карточки заказа про счёт, документы и письмо."""
    rows = []
    if doc.get('bill'):
        rows.append(f'Счёт: №{doc["bill_no"]}' + (' и акт' if doc.get('act') else ''))
    elif st['cash']:
        rows.append('Оплата наличными — счёт и акт не нужны')
    else:
        rows.append('Счёт: не выставлен')
    if st['scans']:
        rows.append(f'Заказчику по e-mail: {st["scans"]}')
    track = let.get('track') or st['track']
    edo = str(st.get('edo') or '').strip()
    if edo:
        try:
            d = f'{edo[8:10]}.{edo[5:7]}.{edo[:4]}' if len(edo) >= 10 and edo[4] == '-' else edo
        except Exception:
            d = edo
        rows.append(f'Оригиналы: отправлены по ЭДО {d}')
    elif not track:
        rows.append('Оригиналы почтой: конверт не оформлен')
    else:  # 7.12 (Евгений): конверт оформлен → в пути (есть статус на почте) → получены
        try:
            from utils import bank_store
            live = bank_store.load('post_status').get(str(track), '')
        except Exception:
            live = ''
        if st['got']:
            rows.append(f'Оригиналы почтой: получены {st["got"]} (трек {track})')
        elif live:
            rows.append(f'Оригиналы почтой: в пути, трек {track} — «{live}»' + (f', отправлены {st["sent"]}' if st['sent'] else ''))
        elif let.get('handed'):
            rows.append(f'Оригиналы почтой: сданы в отделение, трек {track} — статуса на почте ещё нет')
        else:
            rows.append(f'Оригиналы почтой: конверт оформлен (трек {track}) — сдайте на почте')
    status = st['status']
    if status == 'Ожидает документы' and (st.get('got') or edo):
        status = 'Ожидает оплату'
    if status:
        rows.append(f'Оплата: {status}' + (f' ({st["paid"]})' if st['paid'] else ''))
    return rows
