"""Письма из почты → Армада (POST /doc-intake/email, 27.12.2026).

Бот больше не классифицирует письмо и не разбирает заявку сам: вид, поля и текст приходят из Армады.
Армада недоступна/распознавание не настроено — письмо не теряем: очередь повтора + прежний путь (временно),
админам одно понятное предупреждение. mail_dedup/mail_guard/mail_carrier остаются защитой транспорта.
"""
import base64
import logging
import mimetypes
import os
import time

from utils import armada_sync, mail_intake_queue
from utils.busy import run

MAX_FILE = 6 * 1024 * 1024
MAX_TOTAL = 7 * 1024 * 1024
TIMEOUT = 60
WARN_EVERY = 3600
_DOWN_SECONDS = 300
_REJECT = (' 400 ', ' 401 ', ' 403 ', ' 413 ')
_down_until = 0.0
_warned = {}
_retrying = False


def enabled():
    try:
        return bool(armada_sync.cfg().get('enabled'))
    except Exception:
        return False


def _post(payload):
    """POST с токеном бота; при 401/403 — перелогиниться (логика armada_sync._token)."""
    import requests
    base = str(armada_sync.cfg().get('url') or '').rstrip('/')
    if not base:
        raise RuntimeError('armada_sync: url не настроен')
    if not payload.get('spaceId'):
        payload = {**payload, 'spaceId': armada_sync.space_id()}

    def send(token):
        return requests.post(base + '/doc-intake/email', json=payload, timeout=TIMEOUT,
                             headers={'Authorization': 'Bearer ' + token})

    r = send(armada_sync._token())
    if r.status_code in (401, 403):
        r = send(armada_sync._token(force=True))
    if r.status_code >= 400:
        raise RuntimeError(f'АРМАДА POST /doc-intake/email: {r.status_code} {r.text[:200]}')
    return r.json() if r.text else {}


def _payload(letter):
    """Письмо для Армады; None — вложение больше лимита (тогда прежний путь, без очереди)."""
    files, total = [], 0
    if len(letter.get('files') or []) > 10:
        return None
    for name, path in letter.get('files') or []:
        try:
            size = os.path.getsize(path)
            if size > MAX_FILE or total + size > MAX_TOTAL:
                return None
            with open(path, 'rb') as f:
                data = f.read()
        except OSError:
            return None
        mime = mimetypes.guess_type(name)[0] or 'application/octet-stream'
        files.append({'fileName': name, 'mime': mime,
                      'dataUrl': f'data:{mime};base64,' + base64.b64encode(data).decode('ascii')})
        total += size
    space = ''
    try:
        space = armada_sync.space_id()
    except Exception:
        logging.warning('Почта: не узнал spaceId Армады — выясню при отправке', exc_info=True)
    return {
        'spaceId': space,
        'from': letter.get('from') or '', 'subject': letter.get('subject') or '',
        'date': letter.get('date') or '', 'messageId': letter.get('message_id') or '',
        'text': str(letter.get('body') or '')[:20000], 'files': files,
    }


async def _send(letter):
    """→ (ответ, причина_ошибки, payload). Причина: '' | down | too_big | rejected."""
    global _down_until
    if time.time() < _down_until:
        return None, 'down', None
    try:
        payload = await run(_payload, letter)
    except Exception:
        logging.warning('Почта: не собрал письмо для Армады', exc_info=True)
        _down_until = time.time() + _DOWN_SECONDS
        return None, 'down', None
    if payload is None:
        return None, 'too_big', None
    try:
        res = await run(_post, payload)
    except Exception as e:
        text = str(e)
        logging.warning('Почта: Армада не приняла письмо: %s', text[:300])
        if any(code in text for code in _REJECT):
            return None, 'rejected', None
        _down_until = time.time() + _DOWN_SECONDS
        return None, 'down', payload
    if not isinstance(res, dict):
        return None, 'rejected', None
    return res, '', payload


async def _warn(admins, why):
    now = time.time()
    if now - _warned.get(why, 0) < WARN_EVERY:
        return
    _warned[why] = now
    texts = {
        'down': '⚠️ Почта: Армада временно недоступна — письма пока разбираю по-старому, '
                'отправку в Армаду повторю из очереди автоматически.',
        'too_big': '⚠️ Почта: письмо с вложением больше лимита Армады — разобрал по-старому.',
        'rejected': '⚠️ Почта: Армада отклонила письмо (ответ API) — разобрал по-старому. Проверьте доступ бота.',
        'recognition': '⚠️ Почта: в Армаде не настроено распознавание вложений — разбираю пока по-старому. '
                       'Для Армады нужны ключи OCR (YANDEX_API_KEY + YANDEX_FOLDER или DEEPSEEK_API_KEY).',
    }
    try:
        await admins.answer(texts.get(why, '⚠️ Почта: Армада недоступна — разбираю пока по-старому.'))
    except Exception:
        logging.exception('Почта: не сообщил админам о недоступности Армады')


async def _local(admins, letter):
    from utils.mail_kind import handle as by_kind
    return await by_kind(admins, letter)


async def handle(admins, letter):
    """Замена mail_kind.handle для писем: True — письмо обработано (удалить файлы), False — обычный путь."""
    if not enabled():
        return await _local(admins, letter)
    try:
        from utils.mail_sigimg import strip
        strip(letter)  # 27.12: картинки подписи — не документы (раньше это делалось после классификации)
    except Exception:
        logging.exception('Почта: не убрал картинки подписи')
    res, why, payload = await _send(letter)
    if why:
        if why == 'down' and payload:
            try:
                await run(mail_intake_queue.enqueue, payload)
            except Exception:
                logging.exception('Почта: не поставил письмо в очередь Армады')
        await _warn(admins, why)
        return await _local(admins, letter)
    if res.get('kind') in (None, 'unknown') and res.get('recognitionConfigured') is False:
        await _warn(admins, 'recognition')
        return await _local(admins, letter)
    try:  # 27.12: «Данные перевозчика» — транспортная защита сильнее разбора (в т.ч. ответ Re:)
        from utils import mail_carrier
        if mail_carrier.override(letter) and res.get('kind') in ('zayavka', 'manual'):
            res = {**res, 'kind': 'data_carrier', 'kindLabel': 'данные перевозчика', 'fields': {}}
    except Exception:
        logging.exception('Почта: проверка «Данные перевозчика»')
    from handlers.admin.mail_armada_apply import apply_result
    await apply_result(admins, letter, res)
    return True


async def retry_pending(admins, limit=5):
    """Дослать очередь в Армаду; → сколько писем ушло."""
    global _retrying, _down_until
    if not enabled() or _retrying or time.time() < _down_until:
        return 0
    _retrying = True
    sent = 0
    try:
        rows = await run(mail_intake_queue.pending, limit)
        for path, payload in rows:
            try:
                await run(_post, payload)
            except Exception as e:
                text = str(e)
                logging.warning('Почта: очередь Армады — %s', text[:300])
                if not any(code in text for code in _REJECT):
                    _down_until = time.time() + _DOWN_SECONDS
                    break
                continue
            await run(mail_intake_queue.remove, path)
            sent += 1
        if sent:
            await admins.answer(f'✅ Почта: Армада снова на связи — передал из очереди писем: {sent}.')
    except Exception:
        logging.exception('Почта: повтор отправки в Армаду')
    finally:
        _retrying = False
    return sent
