"""Записать «не получилось» в лист «Бот: журнал» (gs/bot_log.py) — в фоне, бот не ждёт таблицу; одинаковое
сообщение — не чаще раза в 10 минут. Плюс обработчик журнала: все ошибки бота (logging.exception) — туда же."""
import logging
import threading
import time

_seen = {}
_lock = threading.Lock()
SECRET_WORDS = ('password', 'пароль', 'token', 'jwt', 'secret')


def note(what, details='', files=()):
    """files — сам документ (копируется сразу: почта удаляет вложения) → Диск «Заметки для Claude», ссылка — в строку.
    30.11 (Евгений: «ты сам возьми их с почты, я не могу») — Claude берёт файл с Диска."""
    key = (what, (details or '')[:80])
    with _lock:
        if time.time() - _seen.get(key, 0) < 600:
            return
        _seen[key] = time.time()
    copies = _keep(files)

    def job():
        links = []
        for path in copies:
            try:
                from gs import notes
                links.append(notes.upload(path))
            except Exception:
                links.append('на сервере: ' + path)
        try:
            from gs import bot_log
            bot_log.add(what, ('Файл: ' + ' '.join(links) + '\n' if links else '') + (details or ''))
        except Exception:
            pass  # журнал не должен ломать бота
    threading.Thread(target=job, daemon=True).start()


def _keep(files):
    import os
    import shutil
    out = []
    folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'files', 'learn')
    for path in files or ():
        try:
            os.makedirs(folder, exist_ok=True)
            dst = os.path.join(folder, f'{int(time.time())}_{os.path.basename(path)}')
            shutil.copy(path, dst)
            out.append(dst)
        except OSError:
            pass
    return out


class SheetHandler(logging.Handler):
    """Ошибки (ERROR и выше) → «Бот: журнал»: сообщение и последние строки следа, без паролей."""
    def __init__(self):
        super().__init__(level=logging.ERROR)

    def emit(self, record):
        try:
            text = record.getMessage()
            tail = ''
            if record.exc_info:
                import traceback
                tail = ''.join(traceback.format_exception(*record.exc_info)[-3:])
            details = (tail or text)
            if any(w in details.lower() for w in SECRET_WORDS):
                details = '(подробности скрыты: в тексте ошибки было слово про пароль/токен — смотрите bot.log)'
            if 'Бот: журнал' in text:
                return
            note('Ошибка: ' + text[:150], details)
        except Exception:
            pass


def install():
    root = logging.getLogger()
    if not any(isinstance(h, SheetHandler) for h in root.handlers):
        root.addHandler(SheetHandler())
