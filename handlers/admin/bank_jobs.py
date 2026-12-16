"""Деньги по выписке Точки (Евгений 25.11): раз в час 9–21 — оплачены ли счета и что поступило;
10:00 — сводка: просрочено, сегодня срок, остаток; «💳 Оплаты» — список неоплаченного."""
import datetime
import logging

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

import config
from utils import bank_store
from utils.busy import run


def _rub(x):
    return f'{float(x or 0):,.0f}'.replace(',', ' ')


def _d(iso):
    return f'{iso[8:10]}.{iso[5:7]}' if iso else 'без срока'


async def _to_admins(bot, text):
    for a in config.admin:
        try:
            await bot.send_message(a, text)
        except Exception:
            logging.exception('Банк: не написали админу %s', a)


def _paid(key, how, date=None):
    bank_store.save_doc(key, status='paid', paid_at=date or datetime.date.today().isoformat(), paid_how=how)
    from utils import pay_cal  # 26.11: «Дата оплаты» в календаре → статус «Оплачено» (формула листа)
    pay_cal.push(key, 'paid', date or datetime.date.today().isoformat())


def check():
    """Синхронно (в потоке): [(текст для админов)]. Первый запуск — только запоминаем старые поступления."""
    from utils import tochka
    if not tochka.enabled():
        return []
    out, st, docs = [], bank_store.load('state'), bank_store.load('docs')
    if not st.get('account'):
        st['account'], st['code'] = tochka.account()
    for key, d in docs.items():  # 1) счета: банк сам сопоставляет оплату (ИНН + сумма + номер счёта)
        if d.get('bill') and d.get('status') != 'paid':
            try:
                if tochka.bill_status(st['code'], d['bill']) == 'payment_paid':
                    _paid(key, 'банк сопоставил со счётом')
                    out.append(f'💰 Оплачен счёт №{d.get("bill_no")}: {d.get("name")}, {_rub(d.get("amount"))} ₽'
                               + (f' (заказ №{d["track_id"]})' if d.get('track_id') else ''))
            except Exception:
                logging.exception('Точка: статус счёта %s', key)
    today = datetime.date.today()
    pending = st.setdefault('stm_pending', {})  # 1.12: не готовая выписка — забрать в следующий раз
    try:
        stm = tochka.statement(st['account'], (today - datetime.timedelta(days=10)).isoformat(), today.isoformat(),  # 2.12: «в обработке» бывает дольше 4 дней
                               pending=pending)
    finally:
        bank_store.save('state', {**bank_store.load('state'), 'stm_pending': pending, 'account': st['account'],
                                  'code': st.get('code')})
    dep = tochka.deposits(stm)  # 8.12: внесение наличных — в «Расчётный счёт» отдельной статьёй, не «поступление без счёта»
    tx = [t for t in tochka.incoming(stm) if t not in dep]
    try:  # 30.11: списания → «Расчётный счёт» (учёт расходов по р/с)
        from utils import spend
        spend.process(tochka.outgoing(stm) + dep)
    except Exception:
        logging.exception('Расходы по р/с')
    first, seen = 'seen' not in st, set(st.get('seen', []))
    docs = bank_store.load('docs')
    unknown = []  # 2.12: «не нашёл» — только если и календарь не узнал (было: «оплачен счёт №78» и тут же «не нашёл»)
    for t in tx:  # 2) выписка: поступления, которые банк к счёту не привязал (или без счёта)
        if t['id'] in seen:
            continue
        seen.add(t['id'])
        if first:
            continue
        same = [k for k, d in docs.items() if d.get('inn') == t['inn'] and abs(float(d.get('amount') or 0) - float(t['amount'])) < 1]
        from utils.pay_split import bills_in  # 7.12: «Оплата по счёту № 81» — именно этот счёт, а не первый с той же суммой
        named = [k for k in same if str(docs[k].get('bill_no')) in bills_in(t.get('purpose'))]
        if named:  # 7.12: «Оплата по счёту № 81» — только счёт №81 (банк его уже сопоставил — второй с той же суммой не трогаем)
            same = named
        match = next((k for k in same if docs[k].get('status') != 'paid'), None)
        if same and not match:  # банк уже сопоставил этот счёт (сообщение «Оплачен счёт №…» выше)
            continue
        if match:
            _paid(match, 'по выписке', t['date'])
            d = docs[match]
            out.append(f'💰 Пришло {_rub(t["amount"])} ₽ от {t["name"]} — {d.get("name")}'
                       + (f', заказ №{d["track_id"]}' if d.get('track_id') else '') + ' оплачен')
        else:
            unknown.append(t)
    matched = set()
    try:  # 26.11: оплаты и в «Платёжный календарь» (там и рейсы без счёта из бота)
        from utils import pay_match
        out += pay_match.run(tx, matched)
    except Exception:
        logging.exception('Платёжный календарь: оплаты из выписки')
    for t in unknown:
        if t['id'] not in matched:
            out.append(f'💰 Поступление {_rub(t["amount"])} ₽ от {t["name"]} (ИНН {t["inn"] or "—"}).\n'
                       f'Назначение: {t["purpose"][:150]}\nСчёт или заказ не нашёл — проверьте в «💳 Оплаты».')
    st['seen'] = sorted(seen)[-500:]
    bank_store.save('state', st)
    return out


async def check_job(bot):
    try:
        for text in await run(check):
            await _to_admins(bot, text)
        from utils.pay_sync import sync  # 8.12: оплачено по календарю (платёж не привязался — Ратибор №79)
        from utils.sent_sync import sync as sent_sync  # 7.12: и отправка оригиналов
        await run(sent_sync)
        done = await run(sync)
        if done:
            await _to_admins(bot, '✅ По «Платёжному календарю» оплачены: ' + '; '.join(done))
        from handlers.admin.pay_pick import notify  # 2.12: платёж не разложился по рейсам — спросить админа
        await notify(bot)
    except Exception:
        logging.exception('Банк: проверка оплат')
    try:
        from handlers.admin.bank_spend import ask  # 30.11: непонятные списания — вопрос админу
        await ask(bot)
    except Exception:
        logging.exception('Расходы по р/с: вопросы')


def unpaid():
    """[(срок, ключ, запись)] неоплаченных счетов, по сроку."""
    docs = bank_store.load('docs')
    return sorted(((d.get('due') or '9999', k, d) for k, d in docs.items() if d.get('bill') and d.get('status') != 'paid'),
                  key=lambda x: x[0])


def summary_text(balance=None):
    today = datetime.date.today().isoformat()
    late = [(due, d) for due, k, d in unpaid() if due < today]
    now = [(due, d) for due, k, d in unpaid() if due == today]
    rows = ['☀️ Деньги на сегодня']
    if balance is not None:
        rows.append(f'Остаток на счёте: {_rub(balance)} ₽')
    if late:
        rows.append('\n⏰ Просрочено:')
        rows += [f'• {d.get("name")}: {_rub(d.get("amount"))} ₽, срок {_d(due)}' for due, d in late]
    if now:
        rows.append('\n📅 Срок сегодня:')
        rows += [f'• {d.get("name")}: {_rub(d.get("amount"))} ₽' for due, d in now]
    if not late and not now:
        rows.append('Просрочек нет, сегодня сроков нет.')
    from utils.spend import yesterday_text  # 30.11: вчерашние списания по статьям
    if yesterday_text():
        rows.append('\n' + yesterday_text())
    from handlers.admin.bank_post import not_sent  # 26.11: напомнить отправить документы
    left = not_sent()
    if left:
        rows.append('\n📮 Документы не отправлены: ' + ', '.join(f'№{d.get("bill_no")} {d.get("name")}' for d in left[:8]))
    from utils.to_send import summary_line  # 7.12: конверт оформлен, но не сдан на почте
    rows += [summary_line()] if summary_line() else []
    from utils.post_cost import line as post_line  # 8.12: баланс Почты — ячейка «Платёжного календаря»
    pl = post_line()
    rows += [pl] if pl else []
    return '\n'.join(rows)


async def summary_job(bot):
    from utils import tochka
    if not tochka.enabled():
        return
    balance = None
    try:
        st = bank_store.load('state')
        balance = await run(tochka.balance, st['account']) if st.get('account') else None
    except Exception:
        logging.exception('Точка: остаток')
    try:  # 7.12: отправка из календаря/писем Почты → записи бота (иначе «документы не отправлены» врёт)
        from utils.sent_sync import sync as sent_sync
        await run(sent_sync)
    except Exception:
        logging.exception('Сводка: сверка отправки')
    from utils.scheduler import post_track_job  # 8.12: статусы писем — свежие до сводки («конверт оформлен» не врёт)
    await post_track_job(bot)
    await _to_admins(bot, summary_text(balance))


async def payments(query: CallbackQuery):
    """«💳 Оплаты»: неоплаченные счета + выставить новый."""
    if query.from_user.id not in config.admin:
        return
    try:  # 8.12: сначала — что оплачено по календарю, чтобы список не врал
        from utils.pay_sync import sync
        await run(sync)
    except Exception:
        logging.exception('Оплаты: сверка с календарём')
    try:  # 2.12: кто, сколько и когда — по «Платёжному календарю» (там сроки по заявкам, наличные, ЭДО)
        from utils.pay_view import calendar_text
        text = await run(calendar_text)
    except Exception:
        logging.exception('Оплаты: календарь')
        rows = [f'• {d.get("name")}: {_rub(d.get("amount"))} ₽, срок {_d(due if due != "9999" else "")}'
                + (f' (заказ №{d["track_id"]})' if d.get('track_id') else '') for due, k, d in unpaid()]
        text = '💳 Ждём оплату:\n' + '\n'.join(rows) if rows else '💳 Все выставленные счета оплачены.'
    m = InlineKeyboardMarkup(row_width=1)
    for due, k, d in unpaid()[:8]:  # 25.11: отправить документы ещё раз / себе на проверку — без новой заявки
        m.add(InlineKeyboardButton(text=f'📤 Отправить письмо: №{d.get("bill_no", "")} · {(d.get("name") or "")[:18]}', callback_data=f'bkm_{k}'))  # 16.12: понятно, что это отправка
    m.add(InlineKeyboardButton(text='📮 Документы: отправили / получили', callback_data='bkp_list'))  # 26.11
    from handlers.admin.bank_check_now import button as check_button  # 7.12: проверить оплаты сейчас
    m.add(InlineKeyboardButton(text='➕ Выставить счёт / акт', callback_data='bk_new'), check_button())
    m.add(InlineKeyboardButton(text='📮 Оригиналы не отправлены', callback_data='tosend'))  # 7.12 (Евгений)
    await query.message.answer(text, reply_markup=m)


async def oplata_cmd(message: Message):
    """16.12 (Евгений: «/oplata» → пустое «Выберите, что сделать»): /oplata — та же «💳 Оплаты»,
    что кнопка в админ-панели: кто, сколько и когда должен заплатить (по «Платёжному календарю»)."""
    if message.from_user.id not in config.admin:
        return
    import types
    await payments(types.SimpleNamespace(from_user=message.from_user, message=message))


def register_bank_jobs(dp: Dispatcher):
    dp.register_callback_query_handler(payments, lambda c: c.data == 'bank_list', state='*')
    dp.register_message_handler(oplata_cmd, commands=['oplata'], state='*')  # 16.12: /oplata — «💳 Оплаты»
