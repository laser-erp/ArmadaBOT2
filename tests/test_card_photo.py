"""1.12: карточка «Ратибора» сфотографирована с экрана — подписи «ИНН/КПП/БИК» потерялись, числа на своих строках
остались; банк — «‚: Наименование банка ФИЛИАЛ «…» + «АЛЬФА-БАНК»» на следующей строке. Запуск: python tests/test_card_photo.py"""
import os
import sys
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.modules.setdefault('config', types.SimpleNamespace(admin=[1]))
from utils import requisites as R  # noqa: E402

ocr = ('Карточка предприятия\nКраткое наименование ООО «Ратибор»\nАдрес электронной почты info@ratibormk.ru\n'
       '6685207237\n668501001\n1 4226600084303\n‚ | Наименование банка ФИЛИАЛ «ЕКАТЕРИНБУРГСКИЙ\n| «АЛЬФА-БАНК»\n'
       '046577964\n301018 10100000000964\n407028 10038440001081\n')
inn, name = R.company(ocr)
assert inn == '6685207237' and name == 'ООО «Ратибор»', (inn, name)
req = R.parse(ocr, inn)
assert req['kpp'] == '668501001' and req['bankCorrAccount'] == '30101810100000000964', req
assert req['accountId'] == '40702810038440001081/046577964', req
assert req['bankName'].startswith('ФИЛИАЛ «ЕКАТЕРИНБУРГСКИЙ» ') and 'АЛЬФА-БАНК' in req['bankName'], req
assert R.company('Позвоните 9650730002')[0] == ''  # не карточка — голое число не ИНН
from utils.zayavka_text import _numbers  # noqa: E402
assert _numbers(ocr) >= 5 and _numbers('Карточка предприятия') == 0
print('OK')
