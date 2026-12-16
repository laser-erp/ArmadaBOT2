"""Самообучение без правок (Евгений 1.12: «я не хочу сам править заявки!»). Правильный ответ бот узнаёт сам, по ходу
работы: заказ рассчитан («Рассчитать заказ») — заказчик и ставка верные; маршрут и контакты — из таблицы, «Дописать в
заявку» и ответов заказчика (utils/order_info). Сравниваем с тем, что бот прочитал из заявки:
совпало — заявка становится образцом «так читаются заявки этого заказчика» (их видит нейросеть, utils/llm_fields);
не совпало — запись в «Бот: журнал» (Claude правит правила). Паспорт/ВУ в образец не попадают."""
import datetime
import json
import logging
import os
import re
import threading

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'files', 'learn', 'examples.json')
KEEP = 200
COLS = {14: 'с НДС', 15: 'без НДС', 16: 'наличные'}  # O, P, Q основной таблицы


def load():
    try:
        with open(PATH, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _save(items):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, 'w', encoding='utf-8') as f:
        json.dump(items[-KEEP:], f, ensure_ascii=False, indent=1)


def _words(s):
    return set(re.findall(r'[а-яёa-z0-9]{3,}', str(s or '').lower().replace('ё', 'е')))


def norm(name):
    """Название без ООО/ИП, кавычек и регистра (как gs.customers.norm, но без Google — бот не ждёт таблицу).
    16.12: убираем и полные формы («общество с ограниченной ответственностью», «индивидуальный предприниматель»)."""
    s = re.sub(r'[«»"\'()]', ' ', str(name or '').lower().replace('ё', 'е'))
    s = re.sub(r'(?:публичное |закрытое |открытое )?(?:акционерное общество|общество с ограниченной ответственностью)'
               r'|индивидуальный предприниматель', ' ', s)
    s = re.sub(r'\b(ооо|оао|зао|пао|ао|ип|тк|гк)\b', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def same(key, a, b):
    """Прочитанное a и верное b — одно и то же? Адреса — по словам, ставка — по числу, заказчик — без ООО/кавычек."""
    if not b:
        return True  # верного не знаем — не судим
    if not a:
        return False
    if key == 'price':
        return int(float(a)) == int(float(b))
    if key in ('load', 'unload'):
        wa, wb = _words(a), _words(b)
        return bool(wa & wb) and (len(wa & wb) >= 2 or wb <= wa or wa <= wb)
    if key == 'customer':
        return norm(a) == norm(b) or norm(a) in norm(b) or norm(b) in norm(a)
    return str(a).strip().lower() == str(b).strip().lower()


def truth(track_id):
    """Что на самом деле было в заказе: заказчик/ставка/НДС — из основной таблицы (после расчёта), адреса и контакты —
    из всех заявок заказа и дописанного (utils/order_info)."""
    from gs.gs import _book, find_id
    from gs.sheets import main as sheet_main
    from utils.order_info import fields_for
    r = sheet_main(_book()).row_values(find_id(str(track_id))) + [''] * 30
    out = {k: v for k, v in fields_for(track_id).items() if k in ('load', 'unload', 'load_contact', 'unload_contact')}
    out['customer'] = r[5].strip()
    for i, nds in COLS.items():
        digits = re.sub(r'[^\d]', '', str(r[i]).split(',')[0])
        if digits:
            out['price'], out['nds'] = int(digits), nds
            break
    return out


def check(track_id):
    """Заказ рассчитан → сравнить и запомнить. → {'diff': [...]} или None (нет заявки от заказчика)."""
    from utils import zayavka_queue as zq
    from utils.zayavka_table import mask_personal
    _, meta = zq.for_track(track_id)
    if not meta or not zq.full(meta) or not meta.get('text'):
        return None
    read = (meta.get('fields') or {}).get('read_fields') or meta.get('fields') or {}
    real = truth(track_id)
    diff = [k for k in ('customer', 'price', 'nds', 'load', 'unload') if not same(k, read.get(k), real.get(k))]
    text = '\n'.join(mask_personal(meta['text'].splitlines()))
    ex = {'track_id': str(track_id), 'inn': (meta.get('fields') or {}).get('inn') or '', 'at': f'{datetime.date.today()}',
          'customer': real.get('customer') or read.get('customer') or '', 'text': text[:2500],
          'fields': {**{k: read.get(k) for k in ('date', 'time', 'cargo', 'inn') if read.get(k)},
                     **{k: v for k, v in real.items() if v}}, 'diff': diff}
    items = [e for e in load() if e.get('track_id') != str(track_id)] + [ex]
    _save(items)
    if diff:
        from utils.learn_log import note
        note(f'Самообучение: заказ №{track_id} — в заявке прочитал не так: ' + ', '.join(diff),
             '\n'.join(f'{k}: прочитал «{read.get(k) or "—"}», верно «{real.get(k)}»' for k in diff))
    return ex


def check_later(track_id):
    def job():
        try:
            check(track_id)
        except Exception:
            logging.exception('Самообучение: заказ %s', track_id)
    threading.Thread(target=job, daemon=True).start()


def examples_for(inn='', customer='', n=2):
    """Последние проверенные заявки этого заказчика (по ИНН, иначе по названию) — образцы для нейросети."""
    got = [e for e in reversed(load()) if (inn and e.get('inn') == inn) or
           (not inn and customer and norm(customer) and norm(e.get('customer')) == norm(customer))]
    return got[:n]
