"""Рассылки и реклама на почте — тихо, в журнал, не в чат (Евгений 1.12: письмо «Семинары… ТОиР» — бот писал «не понял,
что это» → «сделать»). Заказчиков, известных отправителей и письма с заявками/карточками это НЕ касается: тихо — только
если отправитель незнакомый и (правила ИЛИ нейросеть YandexGPT) говорят «рассылка/реклама/приглашение»."""
import json
import logging
import re
from email.utils import parseaddr

WORDS = (r'(?i)семинар|вебинар|конференц|форум|выставк|курс\w*\s+повышен|обучени|приглаша\w*\s+(?:вас|принять)|'
         r'рассылк|отписат|unsubscribe|акци[яи]|скидк|спецпредложен|распродаж|промокод|бонус')
PROMPT = ('Письмо пришло в транспортную компанию (грузоперевозки). Это рассылка/реклама/приглашение на мероприятие или '
          'деловое письмо (заявка на перевозку, документы, вопрос по заказу, оплата)? Ответь только JSON: '
          '{"ad": true|false}')


def known(sender):
    """Отправитель — наш заказчик или уже писал по делу (почта в карточках заказчиков, в переписке с ботом)."""
    from utils import bank_store
    addr = parseaddr(sender or '')[1].lower()
    if not addr:
        return False
    dom = addr.split('@')[-1]
    mails = [str(c.get('email', '')).lower() for c in bank_store.load('clients').values()]
    mails += [str(r.get('to', '')).lower() for r in bank_store.load('mail_sent').values()]
    return any(addr == m or (m and m.split('@')[-1] == dom and dom not in ('mail.ru', 'yandex.ru', 'gmail.com', 'bk.ru',
                                                                           'inbox.ru', 'list.ru', 'ya.ru', 'rambler.ru'))
               for m in mails)


def _llm(text):
    from utils.llm_fields import _cfg, URL
    cfg = _cfg()
    if not cfg:
        return None
    import requests
    key, folder, model = cfg
    req = {'modelUri': f'gpt://{folder}/{model}', 'completionOptions': {'stream': False, 'temperature': 0, 'maxTokens': '30'},
           'messages': [{'role': 'system', 'text': PROMPT}, {'role': 'user', 'text': text[:3000]}]}
    try:
        r = requests.post(URL, json=req, timeout=30, headers={'Authorization': f'Api-Key {key}', 'x-folder-id': folder})
        r.raise_for_status()
        m = re.search(r'\{.*\}', r.json()['result']['alternatives'][0]['message']['text'], re.S)
        return bool(json.loads(m.group()).get('ad')) if m else None
    except Exception:
        logging.warning('YandexGPT: рассылка или нет — не ответил, по правилам', exc_info=True)
        return None


def is_ad(letter):
    """True — рассылка от незнакомого: в чат не писать (только журнал)."""
    if known(letter.get('from')):
        return False
    text = f'{letter.get("subject") or ""}\n{letter.get("body") or ""}'
    rule = bool(re.search(WORDS, text))
    ai = _llm(text)
    return ai if ai is not None else rule


def quiet(letter):
    """Рассылка — запись в «Бот: журнал» и True (в чат не писать)."""
    if not is_ad(letter):
        return False
    from utils.learn_log import note
    note('Почта: рассылка — в чат не писал', f'{letter.get("from")} «{letter.get("subject")}»')
    return True
