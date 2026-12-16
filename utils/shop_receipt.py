"""Кассовый чек магазина (Евгений 2.12: прислал боту фото чеков «Парнас» — бот принял их за карточку заказчика
и записал ИНН магазина в «Заказчики»). Признаки фискального чека: ФН/ФД/ФП, РН/ЗК ККТ, «кассовый чек»,
«онлайн-касса», «приход». Такой документ — расход, а не реквизиты.
16.12 (Евгений: «а бот сам из чека не может читать? нужно вписывать что купил?»): parse() — что куплено, сумма,
продавец/АЗК, дата: нейросеть Яндекса по тексту OCR (исправляет ошибки распознавания), если её нет/не ответила —
простые правила. Контекст чека хранится (bank_store 'receipt_ctx') — кнопка «💸 Внести в расходы» сразу
подставляет всё в расход, спрашивает только машину и чем платили."""
import datetime
import json
import logging
import re

from utils import bank_store

SIGNS = [r'кассов\w*\s+чек', r'онлайн-?\s*касс', r'\b[рз]н\s*ккт\b', r'\bфн\b', r'\bфд\b', r'\bфп\b',
         r'\bприход\b', r'\bитог\b', r'безналичными', r'\bккт\b']
KEY = 'receipt_ctx'
BAD = (r'кассов|чек|итог|сумм|ндс|безналич|банковск|карта|кассир|ккт|ккт|инн|фн\b|фд\b|фп\b|приход|место\s+расч|'
       r'смена|сайт|телефон|адрес|ооо|азк|рн-|рн |северо|придорож|литера|д\.\s*\d|ул\.|пр-|проспект|шоссе|'
       r'спасибо|покупк|документ|чек|№|итого')


def is_shop_receipt(text):
    t = (text or '').lower()
    return sum(bool(re.search(s, t)) for s in SIGNS) >= 3


def _num(s):
    t = re.sub(r'\s+', '', str(s or '').replace(',', '.'))
    m = re.search(r'(\d{1,7})(?:\.(\d{2}))?', t)
    if not m:
        return 0
    return int(m.group(1)) + (int(m.group(2)) / 100 if m.group(2) else 0)


def total_num(text):
    """Сумма по чеку числом: «ИТОГ =460.00», «итог _ ~=460.00», «БЕЗНАЛИЧНЫМИ =460 .00» → int/float или 0."""
    t = str(text or '')
    for p in (r'(?i)\bитог\w*[^\d\n]{0,18}(\d[\d\s]{0,11}(?:[.,]\d{2})?)',
              r'(?i)безналичн\w*[^\d\n]{0,10}(\d[\d\s]{0,11}(?:[.,]\d{2})?)',
              r'(?i)\bвсего\b[^\d\n]{0,18}(\d[\d\s]{0,11}(?:[.,]\d{2})?)'):
        m = re.search(p, t)
        if m:
            v = _num(m.group(1))
            if 10 <= v <= 10_000_000:
                return int(v) if v == int(v) else v
    amts = [_num(x) for x in re.findall(r'=\s*(\d[\d\s]{0,11}[.,]\d{2})', t)]
    amts = [a for a in amts if a >= 10]
    if not amts:
        return 0
    best = max(set(amts), key=amts.count)
    return int(best) if best == int(best) else best


def total(text):
    """Сумма по чеку строкой («1285» / «460.5») или '' — как раньше (совместимость)."""
    v = total_num(text)
    return '' if not v else (str(int(v)) if v == int(v) else str(v))


def _rule_name(text):
    for line in str(text or '').splitlines():
        s = re.sub(r'\s+', ' ', line).strip(' .,;:-=')
        if len(s) < 4 or not re.search(r'[а-яёa-z]{3}', s, re.I):
            continue
        if re.search(BAD, s, re.I) and not re.search(r'(?i)стеклоом|жидкост|масл|фильтр|топлив|омывател|незамерз', s):
            continue
        if re.search(r'\d+[.,]\d{2}', s) or s.count(' ') >= 2:
            return s[:90]
    return ''


def _rule_supplier(text):
    t = str(text or '')
    parts = []
    # «ООО» иногда OCR читает как «000», кавычки бывают “ ” — допускаем
    m = re.search(r'(?i)(?:\bООО|[О0]{3})\s*[«"“\']?\s*([А-ЯЁA-Z][^»"”\'\n,]{2,40})', t)
    if m:
        parts.append('ООО «' + m.group(1).strip() + '»')
    m = re.search(r'(?i)\bАЗК\s*№?\s*(\d+)\s*[«"“\']?([^»"”\'\n,]{2,25})?', t)
    if m:
        parts.insert(0, 'АЗК ' + m.group(1) + (f' «{m.group(2).strip()}»' if m.group(2) else ''))
    return ', '.join(dict.fromkeys(parts))[:100]


def _rule_date(text):
    m = re.search(r'(\d{1,2})\.(\d{1,2})\.(20\d{2}|\d{2})\s+([01]?\d|2[0-3])[:.](\d{2})', str(text or ''))
    if not m:
        return ''
    y = m.group(3) if len(m.group(3)) == 4 else '20' + m.group(3)
    return f'{int(m.group(1)):02d}.{int(m.group(2)):02d}.{y} {int(m.group(4)):02d}:{m.group(5)}'


PROMPT = ('Ты читаешь кассовый чек (текст распознан с ошибками). Верни только JSON-объект: '
          '{"name": "что куплено — кратко по-русски, исправив ошибки распознавания (например: Стеклоомыватель Pulsar -10, 3,5 л)", '
          '"sum": "итоговая сумма числом без пробелов", '
          '"supplier": "продавец/АЗК (например: АЗК 402 «Придорожная», ООО «РН-Северо-Запад»)", '
          '"date": "дата и время ДД.ММ.ГГГГ ЧЧ:ММ"}. Чего нет в тексте — пустая строка. Ничего не выдумывай.')


def _llm(text):
    """Нейросеть Яндекса: чек → {name, sum, supplier, date}; нет ключа/ошибка — {}."""
    try:
        from utils.llm_fields import _cfg, URL
        cfg = _cfg()
        if not cfg:
            return {}
        import requests
        key, folder, model = cfg
        body = {'modelUri': f'gpt://{folder}/{model}', 'completionOptions': {'stream': False, 'temperature': 0,
                                                                              'maxTokens': '300'},
                'messages': [{'role': 'system', 'text': PROMPT}, {'role': 'user', 'text': str(text)[:4000]}]}
        r = requests.post(URL, json=body, timeout=40, headers={'Authorization': f'Api-Key {key}', 'x-folder-id': folder})
        r.raise_for_status()
        ans = r.json()['result']['alternatives'][0]['message']['text']
        m = re.search(r'\{.*\}', ans, re.S)
        return json.loads(m.group()) if m else {}
    except Exception:
        logging.exception('Чек: нейросеть не разобрала — остаются правила')
        return {}


def parse(text):
    """Кассовый чек → {'name','sum','supplier','date'} (нейросеть + правила; правила заполняют пустое)."""
    t = str(text or '')
    out = {'name': _rule_name(t), 'sum': total_num(t), 'supplier': _rule_supplier(t), 'date': _rule_date(t)}
    llm = _llm(t) or {}
    for k in ('name', 'supplier', 'date'):
        v = str(llm.get(k) or '').strip()
        if v:
            out[k] = v[:120]
    ls = _num(llm.get('sum'))
    if 10 <= ls <= 10_000_000:
        out['sum'] = int(ls) if ls == int(ls) else ls
    return out


def _ctx_all():
    return bank_store.load(KEY) or {}


def save_ctx(ctx_id, rec, uid=None):
    """Запомнить разобранный чек (для кнопки «Внести в расходы» и старых сообщений)."""
    data = _ctx_all()
    items = data.get('items') or {}
    items[str(ctx_id)] = {**rec, 'at': datetime.datetime.now().isoformat(timespec='minutes')}
    week = (datetime.datetime.now() - datetime.timedelta(days=7)).isoformat(timespec='minutes')
    items = {k: v for k, v in items.items() if str(v.get('at') or '') >= week}
    data['items'] = items
    if uid:
        data.setdefault('last', {})[str(uid)] = str(ctx_id)
    bank_store.save(KEY, data)
    return items[str(ctx_id)]


def get_ctx(ctx_id):
    return (_ctx_all().get('items') or {}).get(str(ctx_id)) or None


def last_ctx(uid, hours=24):
    """Последний разобранный чек этого админа (не старше hours) — для старой кнопки «expense_start»."""
    data = _ctx_all()
    cid = (data.get('last') or {}).get(str(uid))
    rec = (data.get('items') or {}).get(str(cid)) if cid else None
    if not rec:
        return None
    try:
        at = datetime.datetime.fromisoformat(str(rec.get('at')))
        if (datetime.datetime.now() - at).total_seconds() > hours * 3600:
            return None
    except ValueError:
        return None
    return rec
