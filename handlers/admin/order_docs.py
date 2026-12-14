"""📤 Документы заказчику (Евгений 1.12: «как мне сейчас „Ракете“ отправить фото документов?» → «да, делай»).
Кнопка в сообщении «Заказ №… закончил»: фото и файлы, которые водитель приложил при закрытии (files/<заказ>/),
— фирменным письмом с info@ ответом в переписку с заказчиком. Счёт не создаётся (оплата на карту, как у «Ракеты»).
Адрес: откуда пришла заявка этого заказа → почта из карточки заказчика → недавние письма от заказчиков → вписать."""
import logging
import os
import re

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

import config
from utils import bank_store, company
from utils.busy import run
from utils import back_btn


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def btn_text(o):
    """Кнопка адреса: название фирмы (адрес — только если фирму не знаем)."""
    return f'📧 {o.get("firm") or o["to"]} ({o["why"]})' if o.get('firm') and o['firm'] != o['to'] else f'📧 {o["to"]} ({o["why"]})'


def options(track_id):
    """[{to, message_id, box, subject, why}] — куда можно отправить, лучшее первым."""
    from utils import zayavka_queue as zq
    out, seen = [], set()

    def add(to, why, **kw):
        to = firm_clean(to)  # 11.12: «=?utf-8?b?…?=» больше не попадает в кнопку
        to = re.sub(r'.*<([^>]+)>.*', r'\1', to or '').strip().lower()
        if '@' not in to:  # 11.12: это не адрес (например, имя из заголовка) — пропускаем
            return
        # 11.12: все адреса в списке — этого заказчика (фильтр по домену выше), название берём из заявки/заказа
        kw = {**kw, 'firm': firm_label(own or clients_fill.name_for(to) or firm_of(to), to)}
        from utils.mail_kind import is_system
        if to and to not in seen and not company.is_ours(to) and not is_system(to):  # 7.12: служебные адреса не предлагаем
            seen.add(to)
            out.append({'to': to, 'why': why, **kw})
    _, meta = zq.for_track(track_id)
    meta = meta or {}
    from utils.firm import firm_of, label as firm_label, clean as firm_clean  # 8.12: на кнопках — названия фирм; 11.12: разбор, сокращение, адрес если названия нет
    from utils import clients_fill  # 11.12: дозаполнить карточку тем, что бот уже знает (нужен и внутри add — до первого вызова)
    own = re.sub(r'\s+', ' ', str((meta.get('fields') or {}).get('name') or '')).strip()[:80]
    if not own:  # 11.12 (Евгений: «пусть бот посмотрит названия в заказах»): в карточке пусто — берём из заказа
        try:
            from handlers.admin.orders_ahead import sheet_names
            own = re.sub(r'\s+', ' ', str(sheet_names().get(str(track_id)) or '')).strip()[:80]
        except Exception:
            own = ''
    add(meta.get('mail_reply_to'), 'откуда пришла заявка', message_id=meta.get('mail_message_id', ''),
        box=meta.get('mail_box', ''), subject=meta.get('mail_subject', ''))
    add(meta.get('mail_to'), 'адрес из заявки')
    inn = meta.get('fields', {}).get('inn')
    try:
        mail = re.sub(r'.*<([^>]+)>.*', r'\1', str(meta.get('mail_reply_to') or '')).strip()
        clients_fill.fill(inn, name=own or clients_fill.name_for(mail), email=mail)
    except Exception:
        logging.exception('Карточка заказчика: не дозаполнили')
    if inn:
        add(bank_store.client(inn).get('email'), 'карточка заказчика')
    # 11.12 (Евгений: «а что бот не знает, чей это трек?»): только адреса ЭТОГО заказчика —
    # чужие фирмы из «недавно писал» больше не подмешиваются (в списке трека был irina@altlines.ru)
    domains = {a.split('@')[-1] for a in seen if '@' in a}
    for r in reversed(list(bank_store.load('mail_replies').values())):
        if len(out) >= 5:
            break
        to = firm_clean(r.get('to') or '')
        m = re.search(r'@([\w.-]+)', to)
        if not m or m.group(1).lower() not in domains:
            continue
        add(to, 'недавно писал', message_id=r.get('message_id', ''), box=r.get('box', ''),
            subject=r.get('subject', ''))
    return out


async def ask(query: CallbackQuery, state: FSMContext):
    await _ask(query.message, state, query.data[len('odoc_'):])


async def docs_cmd(message: Message, state: FSMContext):
    """/docs — документы последнего заказа с приложенными файлами; /docs 17 — заказа №17."""
    arg = (message.get_args() or '').strip()
    tid = arg if arg.isdigit() else None
    if not tid:
        dirs = [d for d in os.listdir('files') if d.isdigit() and _files(d)] if os.path.isdir('files') else []
        tid = max(dirs, key=int) if dirs else None
    if not tid:
        await message.answer('Не нашёл заказов с приложенными фото. Укажите номер: /docs 17')
        return
    await _ask(message, state, tid)


async def _ask(message: Message, state: FSMContext, tid):
    opts = await run(options, tid)
    await state.update_data(odoc={'tid': tid, 'opts': opts})
    m = InlineKeyboardMarkup(row_width=1)
    for i, o in enumerate(opts):
        m.add(_btn(btn_text(o), f'odto_{i}'))
    m.add(_btn('✏️ Вписать адрес', 'odto_w'))
    from handlers.admin.doc_share import buttons as share  # 7.12: в мессенджер
    m.add(*share('od', tid))
    n = len(_files(tid))
    await message.answer(f'Документы по заказу №{tid} ({n} файл.) — кому отправить?', reply_markup=back_btn.add(m))


def _files(tid):
    folder = os.path.join('files', str(tid))
    return [os.path.join(folder, f) for f in sorted(os.listdir(folder))] if os.path.isdir(folder) else []


def send(tid, o):
    """В потоке: письмо с файлами заказа."""
    from utils import mailer, mail_sign
    files = _files(tid)
    if not files:
        raise RuntimeError('у заказа нет приложенных фото/файлов')
    route = ''
    try:
        from gs.gs import find_id, _book
        from gs.sheets import main as sheet_main
        r = sheet_main(_book()).row_values(find_id(str(tid))) + [''] * 8
        route = f'{r[2]}, {r[6]}'.strip(', ')
    except Exception:
        logging.exception('Документы заказчику: маршрут заказа %s', tid)
    box = 'buh' if str(o.get('box', '')).startswith('buh') else 'info'
    subject = o.get('subject') or ''
    subject = (subject if subject.lower().startswith('re:') else f'Re: {subject}') if subject else \
        f'Документы по перевозке{" " + route if route else ""} — {company.get("name")}'
    intro = f'Добрый день!\n\nНаправляем фото документов по перевозке{" (" + route + ")" if route else ""}:'
    items = [f'Фото документа {i + 1}' for i in range(len(files))]
    outro = 'Оригиналы направим Почтой России, трек-номер сообщим. Если нужно что-то ещё — ответьте на это письмо.'
    sign = mail_sign.info_text() if box == 'info' else mail_sign.text()
    body = intro + '\n\n' + '\n'.join('  📎 ' + x for x in items) + '\n\n' + outro + '\n\n--\n' + sign
    att = [(f'Заказ {tid} — документ {i + 1}{os.path.splitext(p)[1]}', open(p, 'rb').read()) for i, p in enumerate(files)]
    mailer.send(o['to'], subject, body, att, o.get('message_id', ''), (intro, items, outro), sign, box)
    try:  # 1.12: в «Платёжный календарь» — что фото/сканы ушли заказчику (столбец O)
        import datetime
        from gs import pay_calendar
        pay_calendar.mark_scans(tid, f'{datetime.date.today():%d.%m.%Y} → {o["to"]} (фото, {len(files)} шт.)')
    except Exception:
        logging.exception('Календарь: отметка о сканах, заказ %s', tid)
    return box, len(files)


async def _go(message: Message, state: FSMContext, o):
    tid = ((await state.get_data()).get('odoc') or {}).get('tid')
    try:
        box, n = await run(send, tid, o)
    except Exception as e:
        logging.exception('Документы заказчику: заказ %s', tid)
        await message.answer(f'❌ Не отправилось: {str(e)[:200]}')
        return
    how = 'в ту же переписку' if o.get('message_id') else 'новым письмом'
    from handlers.admin.post_addr import need, button  # 1.12: оригиналы слать некуда — предложить запросить адрес
    from utils import zayavka_queue as zq
    inn = ((zq.for_track(tid)[1] or {}).get('fields') or {}).get('inn')
    lack = need(inn)
    m = InlineKeyboardMarkup(row_width=1).add(button(inn, tid) if lack else  # 1.12: адрес есть — оформить письмо
                                              InlineKeyboardButton(text='📮 Оформить письмо с оригиналами', callback_data=f'pl_{tid}'))
    m.add(InlineKeyboardButton(text='🖨 Печать: счёт, акт, заявка, конверт', callback_data=f'prn_{tid}'))  # 1.12: одним PDF; 7.12: и подписанная заявка
    await message.answer(f'📤 Документы по заказу №{tid} ({n} файл.) ушли на {o["to"]} (с {box}@{company.get("domain")}, {how}).'
                         + ('\nПочтового адреса для оригиналов у заказчика нет — запросить?' if lack else ''), reply_markup=m)


async def pick(query: CallbackQuery, state: FSMContext):
    data = (await state.get_data()).get('odoc') or {}
    if query.data == 'odto_w':
        await state.set_state('odoc_addr')
        await query.message.answer('Напишите адрес почты заказчика.')
        return
    i = int(query.data[len('odto_'):])
    opts = data.get('opts') or []
    if i >= len(opts):
        await query.message.answer('Устарело — нажмите «📤 Документы заказчику» ещё раз.')
        return
    await query.message.edit_reply_markup(reply_markup=None)
    await _go(query.message, state, opts[i])


async def typed(message: Message, state: FSMContext):
    await state.reset_state(with_data=False)
    addr = (message.text or '').strip()
    if not re.fullmatch(r'[\w.+-]+@[\w-]+(\.[\w-]+)+', addr):
        await message.answer('Это не похоже на адрес почты — нажмите «📤 Документы заказчику» ещё раз.')
        return
    await _go(message, state, {'to': addr})


def register_order_docs(dp: Dispatcher):
    admin = lambda c: c.from_user.id in config.admin  # noqa: E731
    dp.register_callback_query_handler(ask, lambda c: admin(c) and c.data.startswith('odoc_'), state='*')
    dp.register_callback_query_handler(pick, lambda c: admin(c) and c.data.startswith('odto_'), state='*')
    dp.register_message_handler(typed, state='odoc_addr')
    dp.register_message_handler(docs_cmd, lambda m: m.from_user.id in config.admin, commands=['docs'], state='*')
