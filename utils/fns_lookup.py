"""ФНС: реквизиты заказчика по ИНН — та же функция, что «Загрузить» в карточке контрагента АРМАДЫ
(POST /public/inn-lookup: наименование, ИНН, ОГРН, КПП, адрес). Ключи ФНС/DaData лежат в АРМАДЕ, бот их не хранит.
Евгений 14.12: «если заказчика не хватает каких-либо данных, мы должны их подгрузить из ФНС»."""
import logging
import re

import requests

DEFAULT_BASE = 'https://app.armada.sx/armada-api'
TIMEOUT = 8


def api_base():
    try:
        import config
        base = str(getattr(config, 'ARMADA_API_BASE', '') or '').strip().rstrip('/')
        return base or DEFAULT_BASE
    except Exception:
        return DEFAULT_BASE


def valid_inn(inn):
    clean = re.sub(r'\D', '', str(inn or ''))
    return clean if len(clean) in (10, 12) else ''


def lookup(inn, timeout=TIMEOUT):
    """→ {name, inn, ogrn, kpp, address} или None (не нашли / сервис недоступен / лимит)."""
    clean = valid_inn(inn)
    if not clean:
        return None
    try:
        res = requests.post(api_base() + '/public/inn-lookup', json={'inn': clean}, timeout=timeout)
        data = res.json() if res.content else {}
    except Exception:
        logging.exception('ФНС: запрос по ИНН %s не удался', clean)
        return None
    if not isinstance(data, dict) or not data.get('ok'):
        return None
    party = data.get('party')
    return party if isinstance(party, dict) else None
