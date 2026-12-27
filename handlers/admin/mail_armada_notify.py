"""Показ письма из Армады: подписи, суммы, отправка файлов админам (общие помощники mail_armada_apply)."""
import logging
from email.utils import parseaddr


def _full_text(letter, res):
    parts = [letter.get('subject') or '', letter.get('body') or '', res.get('text') or '']
    return '\n'.join(str(x) for x in parts if x).strip()[:20000]


def _fmt_sum(value):
    if value is None or value == '':
        return ''
    if isinstance(value, (int, float)):
        return str(int(value)) if float(value).is_integer() else str(value).replace('.', ',')
    return str(value)


def _info(kind, letter, res, who_default=''):
    fields = res.get('fields') or {}
    who = str(fields.get('supplier') or fields.get('customer') or who_default or '').strip()
    if not who:
        who = parseaddr(letter.get('from') or '')[0] or parseaddr(letter.get('from') or '')[1] or 'письмо'
    sumv = fields.get('sum', fields.get('amount'))
    return {'kind': kind, 'who': who, 'sum': _fmt_sum(sumv), 'due': '', 'short': letter.get('subject') or '',
            '_text': _full_text(letter, res)}


async def _send_files(admins, letter, kind, info):
    bot = getattr(admins, 'bot', None)
    if not bot:
        return
    import config
    from aiogram.types import InputFile
    for name, path in letter.get('files') or []:
        caption = ''
        if kind == 'bill':
            caption = f'🧾 {info.get("who") or "Счёт"}' + (f': {info["sum"]} ₽' if info.get('sum') else '') + f' — {name}'
        elif kind == 'receipt':
            caption = f'🧾 Чек — {name}'
        for a in config.admin:
            try:
                await bot.send_document(a, InputFile(path, filename=name), caption=caption)
            except Exception:
                logging.exception('Почта: документ %s в чат', name)
