"""Условие при подписании заявки (utils/sign_terms). Запуск: python tests/test_sign_terms.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pymupdf as fitz  # noqa: E402
from utils.sign_terms import put_note, NOTE  # noqa: E402

doc = fitz.open()
page = doc.new_page()
put_note(page, (300, 600, 420, 660))
txt = ' '.join(page.get_text().split())
assert 'Подписано с условием' in txt and 'возмещает заказчик' in txt, txt
page2 = doc.new_page()
put_note(page2, (300, 790, 420, 830))  # внизу листа — над подписью
assert 'Подписано с условием' in page2.get_text()
from utils.sign_terms import LAW  # noqa: E402
assert '443' in LAW and '438' in LAW and 'consultant.ru' in LAW
assert NOTE.startswith('Подписано с условием: Штрафы')
# 3.12: под подписью — край листа, над ней — текст заявки (скрин Мирончука): оговорка не на текст
page3 = doc.new_page()
for y in range(560, 790, 12):
    page3.insert_text((300, y), 'Текст заявки строка ' + str(y), fontname='helv', fontsize=8)
r = put_note(page3, (300, 795, 420, 838))
words = [fitz.Rect(w[:4]) for w in page3.get_text('words') if 'Текст' in w[4] or 'строка' in w[4]]
assert not any(r.intersects(w) for w in words), r
assert 'Подписано с условием' in page3.get_text()
print('OK')
