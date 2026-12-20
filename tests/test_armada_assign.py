"""Автоназначение: имя водителя и номер машины сводятся к записям Армады."""
import os, sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,ROOT)
from utils.armada_sync_assign import _find_driver,_find_vehicle,_norm_plate
P={'drivers':[{'id':'d1','name':'Наволоцкий Е.Н.'}],'vehicles':[{'id':'v1','plate':'М277НО 198'}]}
assert _find_driver(P,'Наволоцкий Е.Н.')['id']=='d1'
assert _find_vehicle(P,'М277НО198')['id']=='v1'
assert _norm_plate('М277НО198')==_norm_plate('М277НО 198')
print('OK: водитель и машина находятся')
