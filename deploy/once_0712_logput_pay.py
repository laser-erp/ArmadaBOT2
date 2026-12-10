"""Разово 7.12: ответ «Логистического Пути» (ВетерЭкспресс, 04.12 13:43, «На оплату стоите на 07.12.2026») бот
принял за документ (наш logo.png в цитате) — дату не записал. Записываем обещанную дату и пишем админу."""
import datetime
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import pay_remind  # noqa: E402

pay_remind.set_promised('801', datetime.date(2026, 12, 7))
msg = ('💬 «Логистический Путь» (manager02@veterexpress.com) ответил 04.12: «На оплату стоите на 07.12.2026».\n'
       'Записал в календарь: перевозка 23.11 — 6 000 ₽ — обещанная дата оплаты 07.12.2026.')
subprocess.run([sys.executable, 'deploy/say.py', msg], timeout=60)
print('Логистический Путь: 07.12.2026')
