"""1.12: рассылки от незнакомых — тихо; заказчики и деловые письма — как раньше. Без сети. Запуск: python tests/test_mail_spam.py"""
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.modules.setdefault('config', types.SimpleNamespace(admin=[1]))
from utils import bank_store, mail_spam, llm_fields  # noqa: E402

bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None
bank_store.save('clients', {'9713019667': {'email': 'mail.raketa@yandex.ru'}, '7807039055': {'email': 'mgd@gruzovozkin.pro'}})
llm_fields._cfg = lambda: None  # без нейросети — по правилам
sem = {'from': '"education" <education@tppspb.ru>', 'subject': 'Семинары «Стратегии технического обслуживания…»', 'body': ''}
assert mail_spam.is_ad(sem)
assert not mail_spam.is_ad({'from': 'ООО Ракета <mail.raketa@yandex.ru>', 'subject': 'Скидка на перевозку', 'body': ''})
assert not mail_spam.is_ad({'from': 'buh@gruzovozkin.pro', 'subject': 'Семинар', 'body': ''})  # домен заказчика
assert not mail_spam.is_ad({'from': 'new@firma.ru', 'subject': 'Заявка на перевозку 02.12', 'body': 'Погрузка: Шушары'})
mail_spam._llm = lambda text: False  # нейросеть сказала «деловое» — не прячем, даже если есть «семинар»
assert not mail_spam.is_ad(sem)
print('OK')
