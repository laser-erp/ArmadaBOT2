"""Подпись на скане: нижний блок «Подписи сторон» + черта справа от фамилии.
Координаты — из OCR реальной заявки АС-НОВА (2-я страница, 612×792 pt).
Запуск: python tests/test_pdf_sign_scan.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from types import SimpleNamespace  # noqa: E402
from utils import pdf_sign_scan  # noqa: E402

WORDS = [
    (47.0, 743.0, 89.0, 752.5, 'Подписи'),
    (92.5, 745.0, 127.5, 753.0, 'сторон:'),
    (157.0, 755.5, 193.0, 765.0, 'Джалая'),
    (196.5, 754.5, 216.5, 762.5, 'СА.'),
    (305.0, 761.5, 406.0, 763.5, '______'),
    (409.0, 751.5, 468.0, 760.5, 'Наволоцкий'),
    (471.5, 750.5, 491.0, 759.0, 'EH.'),
]

sign, stamp = pdf_sign_scan.scan_spots(WORDS, 792, 612)
assert 300 < (sign[0] + sign[2]) / 2 < 410, sign
assert sign[1] < 792 and stamp[3] <= 792, (sign, stamp)
assert stamp[0] >= 292 and stamp[2] <= 412, (sign, stamp)
assert abs((stamp[2] - stamp[0]) - 40 * 72 / 25.4) < 0.1, (stamp, 'печать 40 мм')
assert abs((sign[2] - sign[0]) - 40 * 72 / 25.4 * 0.85) < 0.1, (sign, 'подпись соразмерно печати')

# без блока «Подписи сторон» место не выбираем
assert pdf_sign_scan.scan_spots([(900, 100, 1000, 110, '______')], 792, 612) is None

WORDS3 = [
    (64, 747, 106, 756, 'Подписи'), (426, 747, 484, 756, 'Наволоцкий'),
    (351, 87, 404, 95, 'подтверждаю'), (416, 109, 462, 116, 'Наволоцкий'),
    (47, 743, 89, 752, 'Подписи'), (409, 751, 468, 760, 'Наволоцкий'),
]
class P:
    rect = SimpleNamespace(width=612, height=792)
assert len(pdf_sign_scan.scan_fields(WORDS3, P())) == 3, pdf_sign_scan.scan_fields(WORDS3, P())

print('ok: сканированная заявка — подпись и печать на черте справа от Наволоцкого')
