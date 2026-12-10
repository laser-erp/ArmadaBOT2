"""Нейросеть решает, что из письма заказчика нужно водителю (Евгений 1.12: «такие решения должна принимать нейросеть —
YandexGPT, когда подтвердят аккаунт»). Есть ключ и он работает — YandexGPT: {нужно ли, короткий текст водителю без цен
и оплаты}; нет ключа или ошибка — правила utils/driver_info (как было). Паспортные данные в запрос не уходят."""
import json
import logging
import re

PROMPT = ('Ты помогаешь диспетчеру грузоперевозок. Ниже письмо заказчика. Реши, есть ли в нём указания для ВОДИТЕЛЯ: '
          'адрес или как проехать/заехать, время подачи, контакт и телефон на месте, документы (ТТН, пропуск). '
          'Цены, оплату, счета, благодарности водителю не передаём. Ответь только JSON: '
          '{"driver": true|false, "text": "короткое сообщение водителю — только нужное, по строкам, '
          'с телефонами и ссылками как в письме", "found": ["адрес", "телефон", ...]}')


def _ask(body, cfg):
    import requests
    from utils.llm_fields import URL
    key, folder, model = cfg
    req = {'modelUri': f'gpt://{folder}/{model}', 'completionOptions': {'stream': False, 'temperature': 0, 'maxTokens': '600'},
           'messages': [{'role': 'system', 'text': PROMPT}, {'role': 'user', 'text': body[:6000]}]}
    r = requests.post(URL, json=req, timeout=40, headers={'Authorization': f'Api-Key {key}', 'x-folder-id': folder})
    r.raise_for_status()
    m = re.search(r'\{.*\}', r.json()['result']['alternatives'][0]['message']['text'], re.S)
    return json.loads(m.group()) if m else None


def decide(body):
    """→ (что нашли [..], текст водителю). Пусто — водителю не нужно."""
    from utils.driver_info import for_driver
    from utils.llm_fields import _cfg
    cfg = _cfg()
    if cfg and (body or '').strip():
        try:
            from utils.zayavka_table import mask_personal
            got = _ask('\n'.join(mask_personal(body.splitlines())), cfg)
            if got is not None:
                if not got.get('driver') or not str(got.get('text') or '').strip():
                    return [], ''
                return [str(x) for x in (got.get('found') or ['указания'])][:6], str(got['text']).strip()[:3000]
        except Exception:
            logging.warning('YandexGPT: письмо для водителя не разобрал — по правилам', exc_info=True)
    what = for_driver(body)
    return what, (body if what else '')
