"""Разово 30.11: заявка ТЭК «ЮНИОН» (Word, info@, 30.11) распознана плохо → её файл с сервера (files/zayavki/…)
на Диск «Заметки для Claude» + строка в «Бот: журнал» (Евгений: «ты сам возьми их с почты»). Только заявки за
сегодня/вчера от «ЮНИОН»; файл не меняется."""
import datetime
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from gs import bot_log, notes  # noqa: E402

days = {datetime.date.today().strftime('%Y%m%d'), (datetime.date.today() - datetime.timedelta(days=1)).strftime('%Y%m%d')}
for meta_path in sorted(glob.glob('files/zayavki/*/meta.json')):
    zid = os.path.basename(os.path.dirname(meta_path))
    if zid[:8] not in days:
        continue
    meta = json.load(open(meta_path, encoding='utf-8'))
    if 'юнион' not in (meta.get('mail_from', '') + meta.get('text', '')).lower():
        continue
    src = meta.get('src', '')
    try:
        link = notes.upload(src)
    except Exception as e:
        link = f'не загрузил ({e})'
    bot_log.add('Заявка ЮНИОН (30.11) — для разбора', f'Файл: {link}\n{zid} от {meta.get("mail_from")}\n'
                f'{(meta.get("text") or "")[:1300]}')
    print('ЮНИОН:', zid, link)
