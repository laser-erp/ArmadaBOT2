"""Фото заявки: при нехватке пунктов перечитать в другом масштабе (24.11: при 1,9 вторая заявка не читалась).
Без Tesseract: подменяем распознавание — 1-й проход без выгрузки, 2-й с ней. Запуск: python3 tests/test_zayavka_read.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import utils.zayavka_read as zr

A = 'Дата и время подачи автомобиля 24.11.2026 к 09:00\nАдрес погрузки: г.СПб, ул. Салова, 27\nЗаказчик: ООО Ромашка ИНН 7801234567'
B = A + '\nАдрес разгрузки: г.СПб, Московский пр., 65\nКонтактное лицо: Иван +7 911 000-00-00\nСтавка 9 000р. без НДС'
calls = []


def fake_extract(path, scale=1.6):
    calls.append(scale)
    return (A if scale == 1.6 else B), 'фото/скриншот'


zr.extract = fake_extract
text, how, f = zr.read('x.jpg')
assert calls == [1.6, 2.0], calls
assert f['load'].endswith('Салова, 27') and 'Московский' in f['unload'] and f['price'] == 9000, f
assert 'Иван' in f['unload_contact'], f
calls.clear()
zr.extract = lambda path, scale=1.6: (calls.append(scale) or (B, 'фото/скриншот'))
zr.read('y.png')
assert calls == [1.6], calls  # всё нашлось с первого раза — второй раз не читаем
print('OK')
