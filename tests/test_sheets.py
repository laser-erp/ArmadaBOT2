"""Листы по gid: «Основная таблица» не обязана быть первой, переименованный лист находится. python tests/test_sheets.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gs import sheets
class W:
    def __init__(s,i,t): s.id=i; s.title=t
class B:
    def __init__(s): s.ws=[W(57323629,'Платёжный календарь (переименован)'), W(1876439163,'Заказы'), W(5,'Новый')]
    def worksheets(s): return s.ws
    def worksheet(s,t):
        for w in s.ws:
            if w.title==t: return w
        raise Exception('нет')
    @property
    def sheet1(s): return s.ws[0]
b=B()
assert sheets.main(b).title=='Заказы'          # не первый по порядку
assert sheets.ws(b,'Платёжный календарь').id==57323629  # переименован — найден по gid
saved={}
sheets.remember=lambda t,g: saved.__setitem__(t,g)
assert sheets.ws(b,'Новый').id==5 and saved=={'Новый':5}
print('OK')
