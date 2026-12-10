"""«Безналичный» — не наличные (utils/cash_word). Запуск: python tests/test_cash_word.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.cash_word import is_cash  # noqa: E402

assert not is_cash('Условия и форма оплаты: Безналичный расчет, 5 б/д по оригиналам')
assert not is_cash('безналичная оплата') and not is_cash('без наличных') and not is_cash('')
assert is_cash('Наличные (дата оплаты = дата рейса, уточнить)') and is_cash('оплата наличными водителю')
assert is_cash('наличными или безналичным расчётом')
print('OK')
