"""Канал отправки документов по заказчику (11.12: Евгений — «запоминай канал, чтобы не спрашивать»).
Кому-то достаточно ЭДО, кому-то нужна бумага с печатью, кому-то e-mail. Запоминаем по ИНН (или почте),
чтобы в следующий раз бот предлагал привычный путь первым. Хранится в files/bank/channels.json."""
from utils import bank_store

KEY = 'channels'
KINDS = {'edo': 'ЭДО', 'mail': 'бумага (Почта)', 'email': 'e-mail'}


def get(key):
    """'edo' | 'mail' | 'email' | '' — как этот заказчик привык получать документы."""
    k = str(key or '').strip()
    if not k:
        return ''
    v = str((bank_store.load(KEY) or {}).get(k) or '')
    return v if v in KINDS else ''


def set_(key, kind):
    k, v = str(key or '').strip(), str(kind or '')
    if not k or v not in KINDS:
        return ''
    data = bank_store.load(KEY) or {}
    data[k] = v
    bank_store.save(KEY, data)
    return v


def word(kind):
    return KINDS.get(str(kind or ''), '')
