"""Один экземпляр бота (15.12: обновление в 10:34 столкнулось с watchdog — стартовали два процесса разом,
Telegram ответил TerminatedByOtherGetUpdates, самообновление увидело Traceback и откатилось).
Второй экземпляр тихо ждёт (до 25 с), пока первый освободит замок, и выходит без Traceback."""
import fcntl
import logging
import os
import time

PATH = os.environ.get('ARMADABOT_LOCK', '/tmp/armadabot-instance.lock')
_handle = None


def acquire(wait=25):
    """True — замок наш (держим до конца жизни процесса). False — другой экземпляр уже работает."""
    global _handle
    for _ in range(max(1, int(wait))):
        try:
            f = open(PATH, 'a+')
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (OSError, BlockingIOError):
            try:
                f.close()
            except Exception:
                pass
            time.sleep(1)
            continue
        try:
            f.seek(0)
            f.truncate()
            f.write(str(os.getpid()))
            f.flush()
        except Exception:
            logging.exception('single_instance: не записал pid')
        _handle = f
        return True
    return False


def release():
    global _handle
    if _handle:
        try:
            fcntl.flock(_handle.fileno(), fcntl.LOCK_UN)
            _handle.close()
        except Exception:
            pass
        _handle = None
