"""7.12: «Данные перевозчика» — кнопки с названиями фирм, а не адресами. Запуск: python tests/test_pack_firm.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import bank_store  # noqa: E402

from utils import firm  # noqa: E402

bank_store.load = lambda n: {'1': {'name': 'ООО «Ракета»', 'email': 'mail.raketa@yandex.ru, a@b.ru'}}
assert firm.firm_of('Mail.Raketa@yandex.ru') == 'ООО «Ракета»' and firm.firm_of('x@y.ru') == 'x@y.ru'
print('OK')
