"""1.12: токен API трекинга Почты из письма «Отправить настройки на e-mail» — найти, сохранить на сервере, проба.
Без сети. Запуск: python tests/test_pochta_token.py"""
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import pochta_token as pt  # noqa: E402

pt.PATH = os.path.join(tempfile.mkdtemp(), 't.json'); pt.PROBE = os.path.join(tempfile.mkdtemp(), 'p.txt')
tok = 'eyJhbGciOiJSUzUxMiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJodHRwczovL3Bhc3Nwb3J0.abcDEF123_-xyz456'
CALLS = []


def request(method, url, timeout=None, **kw):
    CALLS.append((method, kw))
    ok = method == 'GET' and kw['params'] == {'barcodeList': pt.TRACK} and kw['headers']['Authorization'] == f'ApiKey {tok}'
    return types.SimpleNamespace(status_code=200 if ok else 401, text=f'{{"echo": "{tok}"}}')


sys.modules['requests'] = types.SimpleNamespace(request=request)
assert pt.find(f'Адрес https://postapi.pochta.ru\nТокен авторизации: {tok}\n') == tok and pt.find('нет токена') == ''
assert pt.from_letter({'from': 'Иван <ivan@mail.ru>', 'body': 'привет'}) == ''
out = pt.from_letter({'from': 'noreply@pochta.ru', 'full': f'Настройки API. Токен: {tok}'})
assert '✅' in out and tok not in out and pt.load() == {'token': tok, 'mode': 'GET barcodeList (ApiKey)'}, out
assert tok not in open(pt.PROBE, encoding='utf-8').read()  # в файле пробы токена нет
assert oct(os.stat(pt.PATH).st_mode)[-3:] == '600'
assert 'токена трекинга в нём нет' in pt.from_letter({'from': 'noreply@pochta.ru', 'full': 'Настройки API: токен cBD2dQxxxxxxxxxx'})
# разбор ответа по спецификации: группы статусов → операции; «Готово к вручению» — не вручено
from utils import post_track  # noqa: E402
ans = {'barcode': pt.TRACK, 'trackingItemOperationGroupStatuses': [
    {'title': 'Принято', 'code': 'ACCEPTED', 'originTrackingHistoryItems': [
        {'kind': 0, 'date': '2026-12-01T19:33:00.000+03:00', 'humanStatus': 'Единичный', 'operationType': 1}]},
    {'title': 'Готово к вручению', 'code': 'READY_FOR_DELIVERY', 'originTrackingHistoryItems': [
        {'kind': 0, 'date': '2026-12-03T10:00:00+03:00', 'humanStatus': 'Прибыло в место вручения', 'operationType': 8},
        {'kind': 0, 'date': '2026-12-03T11:00:00+03:00', 'humanStatus': 'Готово к вручению'}]},
    {'title': 'Вручено', 'code': 'DELIVERED', 'originTrackingHistoryItems': [
        {'kind': 0, 'date': '2026-12-04T12:00:00+03:00', 'humanStatus': 'Адресату', 'operationType': 2}]}]}
SEEN = {}


def get(url, params=None, timeout=None, headers=None):
    SEEN.update(url=url, params=params, headers=headers)
    return types.SimpleNamespace(raise_for_status=lambda: None, json=lambda: ans)


sys.modules['requests'] = types.SimpleNamespace(get=get, request=request)
ops = post_track._api(pt.TRACK, tok)
assert SEEN['params'] == {'barcodeList': pt.TRACK} and SEEN['headers']['Authorization'] == f'ApiKey {tok}'
assert post_track.dates(ops) == ('2026-12-01', '2026-12-04'), ops
sys.modules['config'] = types.SimpleNamespace()
assert post_track.dates(post_track.history(pt.TRACK)) == ('2026-12-01', '2026-12-04')  # токен из файла
print('OK')
