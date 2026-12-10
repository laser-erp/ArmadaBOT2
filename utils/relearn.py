"""Отложенные документы — распознать заново после доучивания (Евгений 30.11: «ты его дообучишь и перезапустишь
распознавание? чтобы всё работало штатно»). Непонятый документ из почты или заявку с ненайденными пунктами бот
откладывает (копия файла + от кого письмо). Правила распознавания поменялись (Claude доучил, Евгений обновил
бота) — при следующей проверке почты бот читает отложенное заново и, если стало лучше, присылает как новое письмо.
Не стало лучше за 5 обновлений — забываем. Записи — bank_store 'relearn'."""
import hashlib
import os
import shutil
import time

from utils import bank_store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, 'files', 'relearn')
RULES = ('utils/zayavka_fields.py', 'utils/zayavka_text.py', 'utils/zayavka_read.py', 'utils/zayavka_contacts.py',
         'utils/doc_kind.py', 'utils/requisites.py', 'utils/post_receipt.py')


def version():
    """Отпечаток правил распознавания: поменялся файл правил — поменялась версия."""
    h = hashlib.sha1()
    for rel in RULES:
        try:
            h.update(open(os.path.join(ROOT, rel), 'rb').read())
        except OSError:
            pass
    return h.hexdigest()[:12]


def add(path, name, letter, kind, missing):
    os.makedirs(DIR, exist_ok=True)
    copy = os.path.join(DIR, f'{int(time.time() * 1000)}_{os.path.basename(path)}')
    try:
        shutil.copy(path, copy)
    except OSError:
        return
    items = bank_store.load('relearn')
    key = os.path.basename(copy)
    items[key] = {'path': copy, 'name': name, 'kind': kind, 'missing': list(missing), 'version': version(), 'tries': 0,
                  'letter': {k: letter.get(k, '') for k in ('from', 'subject', 'box', 'reply_to', 'message_id')}}
    bank_store.save('relearn', items)


def due():
    """[(ключ, запись)] — правила поменялись после того, как документ отложили."""
    v = version()
    return [(k, r) for k, r in bank_store.load('relearn').items() if r.get('version') != v and os.path.exists(r['path'])]


def better(rec, kind, missing):
    """Стало лучше? Заявка: нашлось больше пунктов (или раньше вообще не поняли, что это заявка)."""
    if kind != 'zayavka':
        return False
    return rec.get('kind') != 'zayavka' or len(missing) < len(rec.get('missing', []))


def done(key):
    items = bank_store.load('relearn')
    rec = items.pop(key, None)
    bank_store.save('relearn', items)
    if rec:
        try:
            os.remove(rec['path'])
        except OSError:
            pass


def retry_later(key):
    items = bank_store.load('relearn')
    rec = items.get(key)
    if not rec:
        return
    rec['tries'] = rec.get('tries', 0) + 1
    rec['version'] = version()
    if rec['tries'] >= 5:
        bank_store.save('relearn', items)
        done(key)
        return
    bank_store.save('relearn', items)
