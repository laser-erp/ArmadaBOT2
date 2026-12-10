"""Баланс словами (utils/balance_text.py). Запуск: python tests/test_balance_text.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.balance_text import label, short  # noqa: E402

assert short(42759) == '42 759 ₽' and short(-6147) == 'долг 6 147 ₽', short(-6147)
assert label(42759) == 'К выплате: 42 759 ₽'
assert label(-6147).startswith('Долг фирме: 6 147 ₽'), label(-6147)
assert label(0) == 'К выплате: 0 ₽' and label(None) == 'К выплате: 0 ₽'
print('OK')
