"""Разово 8.12 (Евгений: «пересоздай, а то отправление я удалю»): письмо по заказу №21 оформлено по способу оплаты «марки»
(партия №4) — на конверте нет штрихкода. Старое отправление Евгений удаляет в «Почта Бизнес» сам. Здесь — забыть его у бота:
запись письма, «отправлено»/трек в записях и в календаре. После обновления: «📦 Заказы» → №21 → «📮 Письмо с оригиналами»
→ «✅ Оформить» (теперь первым пробуется «Знак онлайн оплаты»)."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_docs, bank_store, pochta_letters  # noqa: E402

TID = '21'
track = ''
try:
    with open(pochta_letters.LETTERS, encoding='utf-8') as f:
        all_ = json.load(f)
    rec = all_.pop(f'armada-{TID}', None)
    track = (rec or {}).get('track', '')
    with open(pochta_letters.LETTERS, 'w', encoding='utf-8') as f:
        json.dump(all_, f, ensure_ascii=False)
    print('Запись письма armada-21:', rec)
except (OSError, ValueError) as e:
    print('Записей писем нет:', e)
key = bank_docs.key_for(track_id=TID)
doc = bank_store.load('docs').get(key)
if doc:
    track = track or str(doc.get('track') or '')
    bank_store.save_doc(key, docs_sent=None, track=None)
    print('Записи счёта: отправка и трек сброшены', key)
try:
    from gs import pay_calendar as pc
    main_row, _ = pc._main_row(TID)
    row = pc.row_of_trip(pc._ws().get_all_values(), main_row)
    if row:
        ws = pc._ws()
        ws.update(f'F{row}', [['']], value_input_option='USER_ENTERED')
        ws.update(f'M{row}', [['']], value_input_option='USER_ENTERED')
        print('Календарь: строка', row, '— отправка и трек очищены')
except Exception as e:
    print('Календарь не тронут:', e)
if track:
    for name in ('post_status', 'track_offer'):
        d = bank_store.load(name)
        if d.pop(track, None) is not None:
            bank_store.save(name, d)
subprocess.run([sys.executable, 'deploy/say.py',
                '📮 Письмо по заказу №21 забыл (оформлено по марке, без штрихкода). Старое отправление удалите в «Почта Бизнес». '
                'Новое: «📦 Заказы» → №21 → «📮 Письмо с оригиналами» → «✅ Оформить» — теперь первым пробуется «Знак онлайн оплаты».'],
               timeout=60)
