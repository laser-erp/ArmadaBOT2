"""Защита от повторной рассылки после восстановления почты из бэкапа (Евгений 27.12.2026).

Восстановление меняет UID: письма снова выглядят «новыми». Если max UID в ящике меньше сохранённого last_uid
или новых писем слишком много — не разбираем пачками: сбрасываем учётчик / просим явное разрешение
(файл files/mail/ALLOW_BULK или MAIL_BULK_OK=1). Так старые заявки не превращаются в новые карточки.
"""
import datetime
import os

from utils import bank_store

KEY = 'mail'
DEFAULT_LIMIT = 50


def _limit():
    try:
        return int(os.environ.get('MAIL_BULK_LIMIT', str(DEFAULT_LIMIT)))
    except ValueError:
        return DEFAULT_LIMIT


def _bulk_ok(folder):
    return os.environ.get('MAIL_BULK_OK') == '1' or os.path.exists(os.path.join(folder, 'ALLOW_BULK'))


def _save(key, **changes):
    all_st = bank_store.load(KEY)
    all_st[key] = {**all_st.get(key, {}), **changes}
    bank_store.save(KEY, all_st)


async def check(bot, admins, user, pending, res, folder, key=None):
    """Проверить ответ чтения почты. → (pending, res); пустые letters — в этом заходе ничего не разбираем."""
    stats = res.get('stats') if isinstance(res, dict) else None
    if not isinstance(stats, dict) or pending is None:
        return pending, res
    key = key or user
    mx = stats.get('max_uid')
    total = int(stats.get('total_new') or 0)
    if mx is not None and mx < pending:  # UID пошли назад — ящик восстановлен из бэкапа
        _save(key, last_uid=mx)
        await admins.answer(
            f'🔄 Почта {user}: UID в ящике сбросились (max {mx} < учётчика {pending}) — похоже на восстановление '
            f'из бэкапа. Учётчик перечитал: старые письма не рассылаю, новые придут с UID > {mx}.')
        return mx, {'last': mx, 'letters': []}
    if total > _limit() and not _bulk_ok(folder):  # слишком много «новых» — не пачкаем чат карточками
        today = datetime.date.today().isoformat()
        all_st = bank_store.load(KEY)
        if (all_st.get(key) or {}).get('guard_day') != today:
            _save(key, guard_day=today)
            await admins.answer(
                f'⚠️ Почта {user}: новых писем {total} (порог {_limit()}) — похоже на восстановление из бэкапа. '
                'Разбор приостановил, чтобы не создать карточки на старые письма. Проверьте ящик; чтобы разобрать '
                'всё, создайте файл files/mail/ALLOW_BULK или MAIL_BULK_OK=1.')
        return pending, {'last': pending, 'letters': []}
    return pending, res
