"""17.12: бот не шлёт письмо заказчику, если этот тип письма отключён в карточке контрагента АРМАДЫ.
Запуск: python tests/test_armada_email.py (без сети)."""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', SMTP_USER='buh@armada.sx', SMTP_PASSWORD='x',
                    SMTP_HOST='mail.armada.sx', IMAP_USER='info@armada.sx', IMAP_PASSWORD='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from utils import armada_email, armada_sync, mailer  # noqa: E402

CALLS = []


def fake_call(method, path, body=None):
    CALLS.append((method, path))
    assert path == '/admin/super/email-policy'
    return {'blocked': [{'id': 'c1', 'name': 'АртДекор', 'inn': '7814717600',
                         'emails': ['Dir@ArtDecor-SPB.ru', 'sklad@artdecor-spb.ru'],
                         'disabled': ['ask', 'remind']}]}


armada_sync.cfg = lambda: {'enabled': True}
armada_sync._call = fake_call
armada_email._cache.update({'at': 0.0, 'by_kind': {k: set() for k in armada_email.KEYS}, 'ok': False})

# выключенные типы (регистр/имя) — не шлём; включённые — шлём; кэш не дёргает АРМАДУ второй раз
assert armada_email.blocked('Дмитрий <DIR@artdecor-spb.ru>', 'ask') is True
assert armada_email.blocked('sklad@artdecor-spb.ru', 'remind') is True
assert armada_email.blocked('dir@artdecor-spb.ru', 'hard') is True  # жёсткое = напоминание
assert armada_email.blocked('dir@artdecor-spb.ru', 'arrive') is False
assert armada_email.blocked('dir@artdecor-spb.ru', 'fail') is False
assert armada_email.blocked('dir@artdecor-spb.ru') is False  # manual включён
assert armada_email.blocked('other@example.ru', 'ask') is False
assert len(CALLS) == 1
assert armada_email.blocked('', 'ask') is False and armada_email.blocked(None, 'ask') is False
# неизвестный тип считается ручным
assert armada_email.blocked('dir@artdecor-spb.ru', 'xxx') is False


# ошибка АРМАДЫ не блокирует отправку (работаем по последнему списку)
def boom(*a, **k):
    raise RuntimeError('network')
armada_sync._call = boom
armada_email._cache['at'] = 0.0
assert armada_email.blocked('dir@artdecor-spb.ru', 'ask') is True

# mailer.send не уходит в SMTP для отключённого типа — понятная ошибка
armada_email.blocked = lambda to, kind='manual': str(to).lower() == 'dir@artdecor-spb.ru' and kind == 'ask'
try:
    mailer.send('dir@artdecor-spb.ru', 'Тема', 'Текст', [], kind='ask')
    raise AssertionError('должно было остановиться')
except mailer.CustomerEmailDisabled as e:
    assert 'АРМАДЕ' in str(e)

print('OK')
