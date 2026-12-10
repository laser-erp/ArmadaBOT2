"""Оформление новой строки заказа — как макрос «ОТ 2023»: формат C:Z из строки-образца 2, высота 40.
Запуск: python3 tests/test_row_style.py"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gs import row_style

paste, height = row_style.requests(1876439163, 797)
cp = paste['copyPaste']
assert cp['pasteType'] == 'PASTE_FORMAT'                                  # только оформление, не значения
assert (cp['source']['startRowIndex'], cp['source']['endRowIndex']) == (1, 2)       # образец — строка 2
assert (cp['destination']['startRowIndex'], cp['destination']['endRowIndex']) == (796, 797)
assert (cp['source']['startColumnIndex'], cp['source']['endColumnIndex']) == (2, 26)    # C..Z
assert height['updateDimensionProperties']['properties'] == {'pixelSize': 40}
many = row_style.requests(1, 783, 796)[0]['copyPaste']['destination']
assert (many['startRowIndex'], many['endRowIndex']) == (782, 796)
sent = []
ws = types.SimpleNamespace(id=7, spreadsheet=types.SimpleNamespace(batch_update=lambda body: sent.append(body)))
row_style.apply(ws, 800)
assert len(sent) == 1 and len(sent[0]['requests']) == 2
print('OK')
