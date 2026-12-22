"""Платёж, который бот не смог разложить по рейсам (utils/pay_split): несколько вариантов или частичная оплата →
админу: платёж и рейсы заказчика кнопками — нажать оплаченные (дата оплаты = дата платежа) и «Готово»."""
from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

import config
from utils import bank_store
from utils.busy import run


def _markup(pid, p):
    m = InlineKeyboardMarkup(row_width=1)
    for i, r in enumerate(p['rows']):
        mark = '✅ ' if r.get('paid') else ('💡 ' if r.get('suggest') else '')  # 16.12: 💡 — похоже на счёт из назначения
        m.add(InlineKeyboardButton(text=f'{mark}{r["trip"][:5]} · {r["amount"]} · {r["name"][:20]}',
                                   callback_data=f'pmk_{pid}_{i}'))
    m.add(InlineKeyboardButton(text='Готово', callback_data=f'pmd_{pid}'))
    return m


async def notify(bot):
    picks = bank_store.load('pay_pick')
    for n, (tid, p) in enumerate(picks.items()):
        if p.get('sent') is not False:
            continue
        p['sent'], p['pid'] = True, str(n)
        if p.get('prepay'):
            text = (f'💰 Платёж {p["amount"]} ₽ от {p["name"]} ({p["date"][8:10]}.{p["date"][5:7]}) — это предоплата.\n'
                    f'Назначение: {p["purpose"] or "—"}\n{p.get("note") or ""}\nОставить авансом.')
            m = InlineKeyboardMarkup(row_width=1)
            m.add(InlineKeyboardButton('Готово — оставить авансом', callback_data=f'pma_{p["pid"]}'))
            for a in config.admin:
                await bot.send_message(a, text, reply_markup=m)
            continue
        text = (f'💰 Платёж {p["amount"]} ₽ от {p["name"]} ({p["date"][8:10]}.{p["date"][5:7]}) — не понял, за какие рейсы.\n'
                f'Назначение: {p["purpose"] or "—"}')
        if p.get('note'):
            text += f'\n{p["note"]}'
        text += '\nНажмите оплаченные рейсы, потом «Готово».'
        for a in config.admin:
            await bot.send_message(a, text, reply_markup=_markup(p['pid'], p))
    bank_store.save('pay_pick', picks)


def _find(pid):
    picks = bank_store.load('pay_pick')
    return picks, next((k for k, p in picks.items() if p.get('pid') == pid), None)


async def toggle(query: CallbackQuery):
    from gs import pay_calendar as pc
    _, pid, i = query.data.split('_')
    picks, key = _find(pid)
    if not key:
        return
    r = picks[key]['rows'][int(i)]
    if not r.get('paid'):
        await run(pc.put, r['row'], 'paid', picks[key]['date'])
        r['paid'] = True
        bank_store.save('pay_pick', picks)
    await query.message.edit_reply_markup(reply_markup=_markup(pid, picks[key]))


async def done(query: CallbackQuery):
    # 16.12 (аудит): «Готово» фиксирует платёж разобранным (иначе pay_split мог переспросить/переразобрать его заново)
    try:
        _, pid = query.data.split('_', 1)
        picks, key = _find(pid)
        if key:
            picks[key]['done'] = True
            picks[key]['sent'] = True
            bank_store.save('pay_pick', picks)
    except Exception:
        import logging
        logging.exception('Платёж: отметка «готово» (pid)')
    try:
        await query.message.delete()
    except Exception:
        await query.message.edit_reply_markup(reply_markup=None)


async def advance(query: CallbackQuery):
    """Предоплата → «оставить авансом»: сопоставить ИНН заказчика по названию, передать в АРМАДУ (/payments/advances)."""
    from utils import armada_sync, advance_sync
    from utils.pay_match import _money, similar
    try:
        _, pid = query.data.split('_', 1)
        picks, key = _find(pid)
        if not key:
            return
        p = picks[key]
        name = str(p.get('name') or '').strip()
        inn = ''
        for k, c in (bank_store.load('clients') or {}).items():
            if isinstance(c, dict) and similar(str(c.get('name') or ''), p):
                inn = str(k)
                break
        client_id = ''
        if inn:
            r = armada_sync.push_client(inn) or {}
            client_id = str(r.get('id') or '')
        amount_kop = int(round(_money(p.get('amount')) * 100))
        res = advance_sync.post_advance(client_id, amount_kop, p.get('date') or '', p.get('purpose') or '', name)
        picks[key]['done'] = True
        picks[key]['sent'] = True
        picks[key]['advance_res'] = res if res else {'ok': False, 'why': 'no_armada'}
        bank_store.save('pay_pick', picks)
    except Exception:
        import logging
        logging.exception('Платёж: аванс (pid)')
    try:
        await query.message.delete()
    except Exception:
        await query.message.edit_reply_markup(reply_markup=None)


def register_pay_pick(dp: Dispatcher):
    admin = lambda x: x.from_user.id in config.admin  # noqa: E731
    dp.register_callback_query_handler(toggle, lambda c: admin(c) and c.data.startswith('pmk_'), state='*')
    dp.register_callback_query_handler(done, lambda c: admin(c) and c.data.startswith('pmd_'), state='*')
    dp.register_callback_query_handler(advance, lambda c: admin(c) and c.data.startswith('pma_'), state='*')
