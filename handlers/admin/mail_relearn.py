"""Почта: отложенные документы — заново после доучивания (вынесено из mail_watch.py 1.12 без изменений)."""
from utils.busy import run


async def _relearn(bot):
    from utils import relearn
    from utils.doc_kind import kind
    from utils.zayavka_read import read, _missing
    from handlers.admin.bank_card import try_card
    from handlers.admin.mail_process import _Admins, _sender, _zayavka
    for key, rec in relearn.due():
        try:
            text, how, fields = await run(read, rec['path'])
        except Exception:
            relearn.retry_later(key)
            continue
        k, _ = kind(text, fields)
        letter = rec['letter']  # 1.12: тему письма НЕ трогаем — она уходит заказчику в ответе; пометка — только админу
        if relearn.better(rec, k, _missing(fields)):
            await _zayavka(bot, letter, rec['name'], rec['path'], text, how, fields, mark=' · 🔁 распознал заново после доучивания')
            relearn.done(key)
        elif k in ('card', 'contract') and await try_card(_Admins(bot), text, fields, _sender(letter)):
            relearn.done(key)
        else:
            relearn.retry_later(key)
