"""4.12: наш logo.png в цитате ответа — не документ. Запуск: python tests/test_mail_own.py"""
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.mail_own import decor  # noqa: E402

d = tempfile.mkdtemp()
small, big = os.path.join(d, 'a'), os.path.join(d, 'b')
open(small, 'wb').write(b'x' * 11177)
open(big, 'wb').write(b'x' * 300_000)
assert decor('logo.png', small) and decor('image001.png', small)
assert not decor('logo.png', big) and not decor('Счёт.pdf', small) and not decor('IMG_1234.jpg', small)
print('OK')
