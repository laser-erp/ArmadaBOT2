"""Подотчёт и авансовый отчёт (utils/advance). Запуск: python tests/test_advance.py"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STORE = {}
sys.modules['utils.bank_store'] = types.SimpleNamespace(load=lambda k: STORE.get(k), save=STORE.__setitem__)
import utils  # noqa: E402
utils.bank_store = sys.modules['utils.bank_store']
from utils import advance  # noqa: E402
import pymupdf as fitz  # noqa: E402

assert advance.left() == 18006
txt = ' '.join(fitz.open(stream=advance.report_pdf(), filetype='pdf')[0].get_text().split())
assert 'Авансовый отчёт № 1 от 02.12.2026' in txt and '16 694' in txt and '18 006' in txt, txt[:300]
assert advance.add_spent('05.12.2026', 2000, 'Масло', 'М277НО198') == 16006
assert len(STORE['advance']['spent']) == 6
print('OK')
