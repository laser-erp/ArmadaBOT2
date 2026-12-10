"""Разово 7.12 (Евгений: «счёт на 12 000 отправлен с другим предыдущим письмом Мирончуку»): счёт №84 (заказ №20)
ушёл в одном конверте со счётом №83 (письмо 03.12, трек 80204028171032) — отметить отправленным, дату и трек — как у №83."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import sent_sync  # noqa: E402
from utils.sent_sync import sync  # noqa: E402

print('Сверка:', sync())  # №83 — из календаря (дата и трек), иначе от него нечего брать
print(sent_sync.attach('84', '83') or 'Мирончук №84: не нашёл счёт или отправку №83 — ничего не менял')
