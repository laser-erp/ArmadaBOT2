"""Кому из заказчиков какие письма на e-mail отключены в АРМАДЕ (17.12).

В карточке контрагента АРМАДЫ есть галочки «Письма заказчику на e-mail» по типам сообщений
(emailNotify: {ask, notice, remind, arrive, fail, manual} = false). Бот перед отправкой письма
спрашивает у АРМАДЫ список отключённых адресов (GET /admin/super/email-policy, супер-токен
из utils.armada_sync) и не шлёт письмо, если этот тип для адреса выключен.

Кэш — 60 секунд. Ошибка сети/АРМАДЫ отправку не блокирует: пишем в лог и работаем по последнему
известному списку (если его ещё не было — считаем, что отключённых нет).
"""
import logging
import time
from email.utils import parseaddr

from utils import armada_sync

KEYS = ('ask', 'notice', 'remind', 'arrive', 'fail', 'manual')
TTL = 60
_cache = {'at': 0.0, 'by_kind': {k: set() for k in KEYS}, 'ok': False}


def _refresh():
    if not (armada_sync.cfg().get('enabled')):
        return False
    try:
        d = armada_sync._call('GET', '/admin/super/email-policy')
        by_kind = {k: set() for k in KEYS}
        for c in (d or {}).get('blocked') or []:
            emails = {str(e).strip().lower() for e in c.get('emails') or [] if '@' in str(e)}
            disabled = c.get('disabled') or []
            if c.get('emailNotify') is False:
                disabled = list(KEYS)
            for k in disabled:
                if k in by_kind:
                    by_kind[k] |= emails
        _cache.update({'at': time.time(), 'by_kind': by_kind, 'ok': True})
        return True
    except Exception:
        logging.warning('АРМАДА: не получил список отключённых писем заказчикам', exc_info=True)
        _cache['at'] = time.time()
        return False


def _addr(to):
    s = str(to or '').strip()
    if '<' in s:
        s = parseaddr(s)[1] or s
    return s.strip().lower()


def blocked(to, kind='manual'):
    """True — этому адресу отключено письмо этого типа в карточке контрагента АРМАДЫ.
    kind: ask | notice | remind | arrive | fail | manual ('hard' считается 'remind')."""
    addr = _addr(to)
    if not addr or '@' not in addr:
        return False
    if kind == 'hard':
        kind = 'remind'
    if kind not in KEYS:
        kind = 'manual'
    if time.time() - _cache['at'] > TTL:
        _refresh()
    return addr in _cache['by_kind'].get(kind, set())
