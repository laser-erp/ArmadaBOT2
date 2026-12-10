"""📧 Проверить почту (Евгений 30.11: «проверить нужно, что бот умеет проверять почту»). По кнопке бот перечитывает
config.py (новый пароль работает без перезапуска) и для buh@ и info@ пробует: вход на чтение (IMAP) — сколько писем
во «Входящих», вход на отправку (SMTP). Пароли не показывает — только «✅ / ❌ причина»."""
import importlib
import smtplib
import ssl

from aiogram import Dispatcher
from aiogram.types import CallbackQuery

import config
from utils.busy import busy, run


def reload_config():
    """Новый пароль в config.py — без перезапуска бота (mailbox/mailer читают config.* при каждом вызове)."""
    try:
        importlib.reload(config)
    except Exception:
        pass


def _smtp(host, user, password):
    ctx = ssl.create_default_context()
    try:
        with smtplib.SMTP_SSL(host, 465, context=ctx, timeout=20) as s:
            s.login(user, password)
    except (OSError, smtplib.SMTPException):
        with smtplib.SMTP(host, 587, timeout=20) as s:
            s.starttls(context=ctx)
            s.login(user, password)


def _why(e):
    if isinstance(e, UnicodeEncodeError):
        return 'в пароле русские буквы — впишите пароль заново (английская раскладка)'
    text = str(e)
    if 'AUTHENTICATIONFAILED' in text.upper() or '535' in text or 'authentication failed' in text.lower():
        return 'неверный пароль'
    return text[:120]


def check():
    from utils import mailbox, mailer
    reload_config()
    rows = []
    for box in mailbox.boxes() or []:
        host, user, password = box
        try:
            c = mailbox._connect(box)
            c.select('INBOX', readonly=True)
            n = len((c.uid('search', None, 'ALL')[1][0] or b'').split())
            c.logout()
            rows.append(f'✅ {user} — читаю, во «Входящих» {n} писем')
        except Exception as e:
            rows.append(f'❌ {user} — не читаю: {_why(e)}')
    for name in ('buh', 'info'):
        host, user, password = mailer.settings(name)
        if not (user and password):
            rows.append(f'— {name}@: отправка не настроена')
            continue
        try:
            _smtp(host, user, password)
            rows.append(f'✅ {user} — отправка работает')
        except Exception as e:
            rows.append(f'❌ {user} — отправка не работает: {_why(e)}')
    return '📧 Проверка почты:\n' + '\n'.join(rows)


async def run_check(query: CallbackQuery):
    if query.from_user.id not in config.admin:
        return
    async with busy(query.message, 'Проверяю почту… (до 30 секунд)'):
        text = await run(check)
    await query.message.answer(text)


async def probe_cmd(message):
    """/pochta — свод замеров входа в почту за сутки (1.12: почему сервер почты не отвечает)."""
    from utils.mail_probe import summary
    await message.answer('📧 Почта за сутки\n' + await run(summary))


def register_mail_check(dp: Dispatcher):
    dp.register_callback_query_handler(run_check, lambda c: c.data == 'mail_check', state='*')
    dp.register_message_handler(probe_cmd, lambda m: m.from_user.id in config.admin, commands=['pochta'], state='*')
