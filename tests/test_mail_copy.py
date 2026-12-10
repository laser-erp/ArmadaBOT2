"""9.12: копия каждого письма заказчику — в ящик отправителя и в info@ (Евгений: «не пришла копия, не вижу, что отправил бот»).
Раньше копия шла только в ящик отправителя: со счётами и актами (buh@) она оседала в buh@, который никто не читает.
Запуск: python tests/test_mail_copy.py"""
import os
import smtplib
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.modules['config'] = types.SimpleNamespace(SMTP_USER='buh@armada.sx', SMTP_PASSWORD='p', IMAP_USER='info@armada.sx',
                                              IMAP_PASSWORD='q', admin=[1])
from utils import mailer

m = mailer.build('log@romashka.ru', 'Документы по заказу №23', 'Текст', [('a.pdf', b'x')], box='buh')
assert m['Bcc'] == 'buh@armada.sx, info@armada.sx', m['Bcc']
m = mailer.build('log@romashka.ru', 'Данные перевозчика', 'Текст', [], box='info')
assert m['Bcc'] == 'info@armada.sx', m['Bcc']  # без повтора

# что реально уйдёт по SMTP: получатели включают оба ящика, заголовка Bcc в письме нет
SENT = {}


class SMTP:
    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def login(self, *a): pass
    def send_message(self, msg, *a, **k):
        SENT['to'] = [x for x in (msg['To'], msg['Bcc']) if x]
        SENT['rcpt'] = a or k


import ssl
smtplib.SMTP_SSL = lambda *a, **k: SMTP()
mailer.send('log@romashka.ru', 'Документы по заказу №23', 'Текст', [], box='buh')
assert SENT['to'] == ['log@romashka.ru', 'buh@armada.sx, info@armada.sx'], SENT
print('OK')
