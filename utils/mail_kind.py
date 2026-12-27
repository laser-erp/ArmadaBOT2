"""Письма не от заказчиков (Евгений 7.12: «письма от Авито, ГСИ и остальных — чтобы бот читал и понимал»).
Счёт поставщика (Билайн, РН-Карт, аренда офиса ГСИ) → «🧾 Счёт к оплате: кто, сумма, срок»; уведомление (ATI.SU —
доступ заканчивается) → одна строка; чек покупки → «внести в расходы?»; реклама/рассылки (Авито, банки, SberB2B,
Руцентр) → молча, в «Бот: журнал». Заказчиков, ответы на наши письма и заявки это не касается — им как раньше.
Известные отправители — по правилам; незнакомые — нейросеть YandexGPT (если есть ключ), иначе как раньше."""
import json
import logging
import re
from email.utils import parseaddr

from utils.mail_carrier import override as _carrier  # 27.12: «Данные перевозчика» — документ, не заявка

# (адрес/домен отправителя, вид, кто)
SENDERS = [
    (r'invoice@beeline\.ru', 'bill', 'Билайн (связь)'),
    (r'rnc\.rosneft\.ru', 'bill', 'РН-Карт (топливные карты)'),
    (r'spb-rent\.info', 'bill', 'Аренда офиса (ГСИ)'),
    (r'skbkontur\.ru', 'bill', 'Контур (ЭДО)'),
    (r'kontur\.ru', 'notice', 'Контур.Диадок'),
    (r'ati\.su', 'notice', 'ATI.SU'),
    (r'pofd\.ru|ofd\.ru|ofd\.yandex|taxcom|1-ofd', 'receipt', 'Чек'),
    (r'sberb2b\.ru|nic\.ru|rosbank\w*\.ru', 'ad', ''),
]
KINDS = ('ad', 'bill', 'notice', 'receipt', 'docs', 'work')
PROMPT = ('Письмо пришло в транспортную компанию. Определи вид: "work" — заказчик/перевозка/заявка/документы по рейсу; '
          '"bill" — счёт или задолженность к оплате от поставщика (связь, топливо, аренда, сервисы); "receipt" — чек об '
          'уже оплаченной покупке; "notice" — важное уведомление сервиса (продление, блокировка, срок); "ad" — реклама, '
          'рассылка, дайджест, предложение услуг. Верни только JSON: {"kind": "...", "who": "кто прислал коротко", '
          '"sum": "сумма к оплате числом или пусто", "due": "срок ДД.ММ.ГГГГ или пусто", "short": "суть в 10 словах"}')


# 7.12 (скрины: «Закрывающие документы по договору с ООО КЕХ еКоммерц» — бот принял за заявку; «Не хватит денег для
# оплаты тарифа» — CSS в чате): у Авито по теме — документы / деньги / остальное реклама
AVITO = [(r'(?i)закрывающ|акт\b|сч[её]т-?фактур|документ', 'docs', 'Авито — закрывающие документы'),
         (r'(?i)не хватит|оплат|тариф|баланс|списан|кошел[её]к|деньг', 'notice', 'Авито'),
         (r'.', 'ad', '')]


AUTO = r'(?i)(^|[._-])(no-?reply|do-?not-?reply|mailer-daemon|notifications?|robot|info\.ofd)([._@-]|$)|zakupki\.gov\.ru'


def is_system(addr):
    """Служебный адрес (noreply, Авито, закупки, ATI, ГСИ, чеки…) — предлагать его «кому отправить документы» не надо
    (Евгений 7.12, скрин: у заказа Мирончука среди адресов tools@avito.ru, eruz@zakupki.gov.ru, no-reply@ati.su)."""
    a = parseaddr(addr or '')[1].lower()
    if not a:
        return False
    if re.search(AUTO, a) or a.endswith('avito.ru'):
        return True
    return any(re.search(pat, a) for pat, _, _ in SENDERS)


def by_sender(sender, subject=''):
    addr = parseaddr(sender or '')[1].lower()
    if addr.endswith('avito.ru'):
        return next((k, w) for p, k, w in AVITO if re.search(p, subject or ''))
    for pat, kind, who in SENDERS:
        if re.search(pat, addr):
            return kind, who
    return None, ''


def money(text):
    """Сумма к оплате из текста: «Итого: 16 239.42 руб.», «К оплате 1 234,50 ₽» → '16 239,42'."""
    t = (text or '').replace('\xa0', ' ')
    hits = re.findall(r'(?i)(?:итого|к оплате|сумма[^\n:]{0,20}|всего|задолженность)\D{0,25}?(\d{1,3}(?:[  ]?\d{3})*'
                      r'(?:[.,]\d{1,2})?)\s*(?:руб|₽|р\.)', t)
    if not hits:
        return ''
    s = hits[-1].replace(' ', ' ').replace('.', ',')
    return s


def due(text):
    m = re.search(r'(?i)(?:оплатить до|срок оплаты|оплат\w* до|до)\s*:?\s*(\d{2}\.\d{2}\.\d{4})', text or '')
    if m:
        return m.group(1)
    m = re.search(r'(?i)(\d{1,2}\s+(?:янв|фев|мар|апр|ма[йя]|июн|июл|авг|сен|окт|ноя|дек)\w*\s+\d{4})\s*г?\.?\s*перестан', text or '')
    return m.group(1) if m else ''


def _llm(letter):
    from utils.llm_fields import _cfg, URL
    cfg = _cfg()
    if not cfg:
        return None
    import requests
    key, folder, model = cfg
    text = f'От: {letter.get("from")}\nТема: {letter.get("subject")}\n{(letter.get("body") or "")[:2500]}'
    req = {'modelUri': f'gpt://{folder}/{model}', 'completionOptions': {'stream': False, 'temperature': 0, 'maxTokens': '200'},
           'messages': [{'role': 'system', 'text': PROMPT}, {'role': 'user', 'text': text}]}
    try:
        r = requests.post(URL, json=req, timeout=30, headers={'Authorization': f'Api-Key {key}', 'x-folder-id': folder})
        r.raise_for_status()
        m = re.search(r'\{.*\}', r.json()['result']['alternatives'][0]['message']['text'], re.S)
        got = json.loads(m.group()) if m else {}
        return got if got.get('kind') in KINDS else None
    except Exception:
        logging.warning('YandexGPT: вид письма — не ответил', exc_info=True)
        return None


def _files_text(letter):
    from utils.zayavka_read import _read
    out = []
    for name, path in letter.get('files') or []:
        if str(name).lower().endswith('.pdf'):
            try:
                out.append(_read(path)[0] or '')
            except Exception:
                pass
    return '\n'.join(out)


def classify(letter):
    """→ {'kind', 'who', 'sum', 'due', 'short'}; kind 'work' — обычная обработка (заказчик, заявка, документы)."""
    from utils.mail_spam import known
    carrier = _carrier(letter)  # 27.12: правило по теме/вложению сильнее нейросети и известных адресов
    if carrier:
        return carrier
    kind, who = by_sender(letter.get('from'), letter.get('subject'))
    # 8.12: известный поставщик (Авито, Билайн…) — по правилам, даже если бот раньше по ошибке завёл его «заказчиком»
    if not kind and (known(letter.get('from')) or known(letter.get('reply_to'))):
        return {'kind': 'work'}
    info = {'kind': kind, 'who': who, 'sum': '', 'due': '', 'short': ''} if kind else (_llm(letter) or {'kind': 'work'})
    if info['kind'] in ('bill', 'receipt', 'notice'):
        text = f'{letter.get("subject") or ""}\n{letter.get("body") or ""}\n{_files_text(letter)}'
        info['_text'] = text
        info['sum'] = info.get('sum') or money(text)
        info['due'] = info.get('due') or due(text)
        info['who'] = info.get('who') or parseaddr(letter.get('from') or '')[0] or parseaddr(letter.get('from') or '')[1]
    return info


def text_for(letter, info):
    subj = (letter.get('subject') or '').strip()
    s = f'{info["sum"]} ₽' if info.get('sum') else ''
    if info['kind'] == 'bill':
        return (f'🧾 Счёт к оплате — {info["who"]}' + (f': {s}' if s else '') + (f', до {info["due"]}' if info.get('due') else '')
                + f'\n«{subj}»' + ('\n📎 ' + ', '.join(n for n, _ in letter['files']) if letter.get('files') else ''))
    if info['kind'] == 'docs':
        return f'📄 {info["who"]}: «{subj}»' + ('\n📎 ' + ', '.join(n for n, _ in letter['files']) if letter.get('files') else '') \
            + '\nФайлы — ниже.'
    if info['kind'] == 'receipt':
        return f'🧾 Чек об оплате — {info["who"]}' + (f': {s}' if s else '') + f'\n«{subj[:120]}»\nЕсли это на машину — внесите в расходы.'
    return f'ℹ️ {info["who"]}: {info.get("short") or subj}' + (f' (срок {info["due"]})' if info.get('due') else '')


async def handle(admins, letter):
    """True — письмо не по перевозкам, разобрано здесь (реклама — молча); False — обычная обработка."""
    from utils.busy import run
    try:
        info = await run(classify, letter)
    except Exception:
        logging.exception('Почта: вид письма')
        return False
    if info.get('kind') in (None, 'work'):
        return False
    if info['kind'] == 'ad':
        from utils.learn_log import note
        note('Почта: реклама/рассылка — в чат не писал', f'{letter.get("from")} «{letter.get("subject")}»')
        return True
    markup, extra = None, ''
    if info['kind'] == 'bill':  # 7.12: учёт счёта, «🏦 Платёжка на подпись», «✅ Оплачено», напоминание о сроке
        from utils import supplier_bills
        from handlers.admin.supplier_bill import markup as bill_markup
        bid = await run(supplier_bills.new, letter, info, info.get('_text', ''))
        if bid:  # 11.12: повтор письма по тому же счёту — тот же id, без второго «счёта к оплате»
            rec = supplier_bills.get(bid)
            if rec.get('name'):  # 11.12: в шапке — поставщик из счёта, а не наша пометка («Аренда офиса»)
                info['who'] = rec['name']
            markup = bill_markup(bid)
            extra = supplier_bills.lines(rec)  # номер, дата, назначение платежа (с предметом из счёта)
        else:  # письмо без суммы и номера счёта — уведомление («новые документы»), а не счёт
            extra = '\nПохоже на уведомление, а не счёт — в оплату не поставил.'
    if info['kind'] == 'receipt':
        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
        markup = InlineKeyboardMarkup().add(InlineKeyboardButton(text='💸 Внести в расходы', callback_data='expense_start'))
    await admins.answer(text_for(letter, info) + extra, **({'reply_markup': markup} if markup else {}))
    # 15.12 (Евгений: «счета... типа прикреплены к сообщению бота, не могу открыть/переслать»): в тексте
    # счёта было «📎 файл», но сам файл не отправлялся (и удалялся после разбора). Теперь счета и чеки
    # присылаются файлами, как документы — можно открыть и переслать.
    if info['kind'] in ('docs', 'bill', 'receipt') and getattr(admins, 'bot', None):
        import config
        from aiogram.types import InputFile
        for name, path in letter.get('files') or []:
            caption = ''
            if info['kind'] == 'bill':
                caption = f'🧾 {info.get("who") or "Счёт"}' + (f': {info["sum"]} ₽' if info.get('sum') else '') + f' — {name}'
            elif info['kind'] == 'receipt':
                caption = f'🧾 Чек — {name}'
            for a in config.admin:
                try:
                    await admins.bot.send_document(a, InputFile(path, filename=name), caption=caption)
                except Exception:
                    logging.exception('Почта: документ %s в чат', name)
    return True
