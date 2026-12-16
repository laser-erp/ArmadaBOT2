"""Заявка у водителя: «✅ Принял» и напоминания (Евгений 24.11: «когда водитель узнает о назначенном заказе?»
→ «конечно добавь»). Чистые функции — что пора сделать с заявкой сейчас; отправляет scheduler (zayavka_jobs).

- не принял за 30 мин — напомнить водителю; за 60 мин — сказать админу;
- вечером накануне (19:00) — «Завтра загрузка…»; за 2 часа до загрузки (если время известно) — «Через 2 часа…».
"""
import datetime
import re

ACCEPT_REMIND = datetime.timedelta(minutes=30)
ACCEPT_WARN = datetime.timedelta(minutes=60)
EVENING_HOUR = 19
BEFORE = datetime.timedelta(hours=2)
FMT = '%Y-%m-%d %H:%M'


def load_at(fields, now):
    """(дата загрузки, время или None) из «Дата и время» заявки; (None, None) — не поняли."""
    s = f'{fields.get("date") or ""} {fields.get("time") or ""}'
    d = re.search(r'\b(\d{1,2})\.(\d{1,2})(?:\.(\d{2,4}))?', s)
    if not d:
        return None, None
    y = int(d.group(3)) if d.group(3) else now.year
    y = y + 2000 if y < 100 else y
    try:
        day = datetime.date(y, int(d.group(2)), int(d.group(1)))
    except ValueError:
        return None, None
    if not d.group(3) and day < now.date() - datetime.timedelta(days=180):
        day = day.replace(year=y + 1)
    rest = s[:d.start()] + ' ' + s[d.end():]
    t = re.search(r'\b(\d{1,2})[:.](\d{2})\b', rest) or re.search(r'(?:^|\s)(?:с|к|в)\s*(\d{1,2})\b()', rest)
    when = None
    if t and int(t.group(1)) < 24:
        when = datetime.time(int(t.group(1)), int(t.group(2) or 0))
    return day, when


def _at(meta, key):
    try:
        return datetime.datetime.strptime(meta.get(key) or '', FMT)
    except ValueError:
        return None


def due(meta, now):
    """Что пора сделать: 'remind' / 'warn' / 'evening' / 'before'."""
    # 16.12 (аудит 2.16): по отменённой/выполненной/уже начатой (есть track_id) заявке не напоминаем
    if not meta.get('sent') or meta.get('replaced_by') or not meta.get('message_id') \
            or meta.get('cancelled') or meta.get('done') or meta.get('track_id'):
        return []
    sent = _at(meta, 'sent_at')
    if not sent:
        return []
    out = []
    if not meta.get('accepted_at'):
        if now - sent >= ACCEPT_REMIND and not meta.get('reminded'):
            out.append('remind')
        if now - sent >= ACCEPT_WARN and not meta.get('warned'):
            out.append('warn')
    day, when = load_at(meta.get('fields', {}), now)
    if not day:
        return out
    start = datetime.datetime.combine(day, when or datetime.time(0, 0))
    end = start if when else datetime.datetime.combine(day, datetime.time(23, 59))
    evening = datetime.datetime.combine(day - datetime.timedelta(days=1), datetime.time(EVENING_HOUR))
    if sent < evening <= now < end and not meta.get('evening_done'):
        out.append('evening')
    if when and sent < start - BEFORE <= now < start and not meta.get('before_done'):
        out.append('before')
    return out


def when_text(fields):
    return ' '.join(x for x in (fields.get('date'), fields.get('time')) if x) or 'без даты'


def short(fields):
    rows = [f'Загрузка: {fields.get("load") or "—"}']
    if fields.get('load_contact'):
        rows.append(f'Контакт: {fields["load_contact"]}')
    if fields.get('unload'):
        rows.append(f'Выгрузка: {fields["unload"]}')
    return '\n'.join(rows)


def text(action, meta):
    f = meta.get('fields', {})
    name, when = meta.get('rider_name', ''), when_text(f)
    if action == 'remind':
        return f'⏰ Подтвердите заявку на {when} — нажмите «✅ Принял».\n{short(f)}'
    if action == 'warn':
        return f'⚠️ {name} не подтвердил заявку на {when} (отправлена {meta.get("sent_at", "")[11:]}).'
    if action == 'evening':
        _, t = load_at(f, datetime.datetime.now())
        return f'⏰ Завтра{f" в {t:%H:%M}" if t else ""} загрузка.\n{short(f)}'
    _, t = load_at(f, datetime.datetime.now())
    return f'⏰ Через 2 часа{f" ({t:%H:%M})" if t else ""} загрузка.\n{short(f)}'
