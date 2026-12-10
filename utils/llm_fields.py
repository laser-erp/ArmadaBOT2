"""Нейросеть Яндекса добирает пункты заявки, которые не нашли правила (Евгений 30.11, Yandex AI Studio).
Правила (utils/zayavka_fields) — первыми; нейросеть только заполняет пустое, найденное правилами не трогает.
Паспорт и ВУ водителя в запрос не уходят (utils/zayavka_table.mask_personal). Нет ключа в config.py — ничего не делаем.
config.py на сервере: YANDEX_API_KEY = '…', YANDEX_FOLDER = 'b1g…' (каталог в Yandex Cloud),
YANDEX_MODEL = 'yandexgpt/latest' (можно не указывать)."""
import datetime
import json
import logging
import re

URL = 'https://llm.api.cloud.yandex.net/foundationModels/v1/completion'
KEYS = {'date': 'дата погрузки ДД.ММ.ГГГГ', 'time': 'время погрузки ЧЧ:ММ', 'load': 'адрес погрузки',
        'load_contact': 'контакт на погрузке: имя, телефон', 'unload': 'адрес выгрузки',
        'unload_contact': 'контакт на выгрузке: имя, телефон', 'price': 'ставка за перевозку, число рублей',
        'nds': '«с НДС», «без НДС» или пусто', 'cargo': 'груз: что, мест, вес, объём',
        'customer': 'заказчик — полное название организации', 'inn': 'ИНН заказчика'}
from utils import company  # noqa: E402
OUR_INN = company.get('inn')  # мы — исполнитель, не заказчик


def _cfg():
    try:
        import config
    except Exception:
        return None
    key, folder = getattr(config, 'YANDEX_API_KEY', None), getattr(config, 'YANDEX_FOLDER', None)
    return (key, folder, getattr(config, 'YANDEX_MODEL', None) or 'yandexgpt/latest') if key and folder else None


def _ask(text, want, cfg, examples=()):
    import requests
    key, folder, model = cfg
    spec = '\n'.join(f'"{k}": {KEYS[k]}' for k in want)
    system = (f'Ты читаешь заявку на грузоперевозку. Исполнитель — {company.get("name")} (ИНН {OUR_INN}), это НЕ заказчик. '
              'Верни только JSON-объект с ключами ниже. Чего нет в тексте — пустая строка. Ничего не выдумывай.\n' + spec)
    for ex in examples:  # 1.12: проверенные заявки этого заказчика — «вот так их читать» (utils/learn_examples)
        f = {k: str(v) for k, v in ex.get('fields', {}).items() if k in want}
        system += f'\n\nОбразец (прошлая заявка этого заказчика):\n{ex.get("text", "")[:1500]}\nВерно: {json.dumps(f, ensure_ascii=False)}'
    body = {'modelUri': f'gpt://{folder}/{model}', 'completionOptions': {'stream': False, 'temperature': 0,
                                                                          'maxTokens': '800'},
            'messages': [{'role': 'system', 'text': system}, {'role': 'user', 'text': text[:12000]}]}
    r = requests.post(URL, json=body, timeout=40,
                      headers={'Authorization': f'Api-Key {key}', 'x-folder-id': folder})
    r.raise_for_status()
    answer = r.json()['result']['alternatives'][0]['message']['text']
    m = re.search(r'\{.*\}', answer, re.S)
    return json.loads(m.group()) if m else {}


def _clean(k, v):
    v = str(v or '').strip()
    if not v:
        return None
    if k == 'date':
        m = re.search(r'(\d{1,2})\.(\d{1,2})\.(20\d{2})', v)
        try:
            return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None
        except ValueError:
            return None
    if k == 'time':
        m = re.search(r'([01]?\d|2[0-3])[:.]([0-5]\d)', v)
        return f'{int(m.group(1)):02d}:{m.group(2)}' if m else None
    if k == 'price':
        digits = re.sub(r'\D', '', v.split(',')[0].split('.')[0])
        return int(digits) if digits and 100 <= int(digits) <= 10_000_000 else None
    if k == 'inn':
        digits = re.sub(r'\D', '', v)
        return digits if len(digits) in (10, 12) and digits != OUR_INN else None
    return v[:300]


CHECK = ('load', 'unload', 'price')  # 1.12: есть образцы заказчика — эти пункты нейросеть читает ещё раз, для сверки


def fill(text, fields):
    """→ (поля, [что дописала нейросеть]). Ошибка, нет ключа, нечего добирать — поля как были.
    1.12: есть проверенные заявки этого заказчика — они идут образцами; адреса и ставку нейросеть читает и там, где
    правила уже нашли: разошлись — в поле 'doubt' (в карточке «⚠️ проверьте»), найденное правилами не трогаем."""
    cfg = _cfg()
    from utils.learn_examples import examples_for
    examples = examples_for(fields.get('inn') or '', fields.get('customer') or '') if cfg else []
    want = [k for k in KEYS if not fields.get(k) or (examples and k in CHECK)]
    if not cfg or not want or not (text or '').strip():
        return fields, []
    from utils.zayavka_table import mask_personal
    safe = '\n'.join(mask_personal((text or '').splitlines()))
    try:
        got = _ask(safe, want, cfg, examples)
    except Exception:
        logging.exception('Нейросеть Яндекса: заявку не дочитали')
        return fields, []
    out, used = dict(fields), []
    from utils.learn_examples import same
    for k in want:
        v = _clean(k, got.get(k))
        if v and not fields.get(k):
            out[k], used = v, used + [k]
        elif v and not same(k, fields[k], v):
            out['doubt'] = out.get('doubt', []) + [f'{KEYS[k].split(",")[0]}: нейросеть прочитала «{v}»']
    return out, used
