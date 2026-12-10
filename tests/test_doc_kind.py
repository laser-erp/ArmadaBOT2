"""Что за документ (utils/doc_kind.py) и журнал «не получилось» (utils/learn_log.py). Запуск: python tests/test_doc_kind.py"""
import logging
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from utils.doc_kind import kind  # noqa: E402

cases = {
    'СВИДЕТЕЛЬСТВО О РЕГИСТРАЦИИ ТС\nМарка ГАЗ': 'sts', 'ВОДИТЕЛЬСКОЕ УДОСТОВЕРЕНИЕ\nDRIVING LICENCE': 'vu',
    'ДОГОВОР АРЕНДЫ ТРАНСПОРТНОГО СРЕДСТВА БЕЗ ЭКИПАЖА №1': 'lease', 'Транспортная накладная № 15': 'ttn',
    'Универсальный передаточный документ': 'upd', 'Акт № 77 от 25.11.2026\nИсполнитель: ООО АРМАДА': 'act',
    'ПЛАТЕЖНОЕ ПОРУЧЕНИЕ № 512': 'payment', 'Счёт на оплату № 5 от 01.12.2026': 'bill',
    'Карточка предприятия ООО «АРМАДА»\nИНН 7802655283\nКПП 781001001': 'own_card',
    'Карточка организации ООО Ромашка ИНН 7801234567': 'card',
    'Кассовый чек\nАО ПОЧТА РОССИИ\n1 РПО № 19435556025852': 'receipt_post',
    'ДОГОВОР-ЗАЯВКА №5 от 25.11.2026\nЗаказчик ООО Ромашка': 'zayavka', 'просто текст': 'unknown',
    'Договор оказания транспортных услуг № 3': 'contract',
}
for text, want in cases.items():
    assert kind(text, {})[0] == want, (text, kind(text, {}))
assert kind('что-то', {'load': 'Салова 27'})[0] == 'zayavka'

# 30.11: письмо ТЭК «ЮНИОН» — PDF-заявка Мирончука (не «чек Почты») и Word-карточка с реквизитами (не заявка)
import types  # noqa: E402
sys.modules.setdefault('config', types.SimpleNamespace())
here = os.path.join(ROOT, 'tests', 'zayavki')
pdf = open(os.path.join(here, 'mironchuk_3011_pdf.txt'), encoding='utf-8').read()
card = open(os.path.join(here, 'mironchuk_card_3011_docx.txt'), encoding='utf-8').read()
from utils.zayavka_fields import parse as zparse  # noqa: E402
assert kind(pdf, zparse(pdf))[0] == 'zayavka', kind(pdf, zparse(pdf))
zf = zparse(pdf)  # 30.11: адрес на две строки «(выгрузка/» + «загрузка)», выгрузка — маршрут на 3 строки
assert zf['load'] == 'Большевиков пр-кт, дом № 52, корпус 9 (выгрузка/загрузка)', zf['load']
assert zf['unload'].endswith('Пр большевиков 52 к9 (выгрузка)') and 'Обручевых' in zf['unload'], zf['unload']
assert kind(card, zparse(card))[0] == 'card', kind(card, zparse(card))
from utils.requisites import company, parse as rparse, contacts  # noqa: E402
inn, name = company(card)
r = rparse(card, inn)
assert inn == '781141917507' and r['accountId'] == '40802810003500022866/044525104' and r['bankName'] == 'ООО «Банк Точка»', r
assert r['bankCorrAccount'] == '30101810745374525104' and r['legalAddress'].startswith('197350, г. Санкт-Петербург'), r
assert contacts(card)['post_address'] == '197348, Санкт-Петербург, Богатырский проспект, дом 12 (для ИП Мирончук К.О.)'
from utils import learn_log  # noqa: E402
sent = []
learn_log.threading.Thread = lambda target, daemon: type('T', (), {'start': lambda self: sent.append(1)})()
learn_log.note('Не понял документ', 'текст')
learn_log.note('Не понял документ', 'текст')  # повтор в 10 минут — не пишем
assert len(sent) == 1
calls = []
learn_log.note = lambda what, details='': calls.append((what, details))
h = learn_log.SheetHandler()
log = logging.getLogger('t'); log.addHandler(h); log.propagate = False
try:
    raise ValueError('IMAP login failed for password=abc')
except ValueError:
    log.exception('Почта: не зашли')
assert calls and calls[0][0] == 'Ошибка: Почта: не зашли' and 'abc' not in calls[0][1], calls
log.info('просто инфо')
assert len(calls) == 1

# 2.12: чек магазина «Парнас» (ИП, ИНН, «ПАО СБЕРБАНК») — не карточка заказчика, а расход
from utils.shop_receipt import is_shop_receipt, total
CHEK = """ОНЛАЙН-КАССА АТОЛ Парнас г.Санкт-Петербург ул.Домостроительная, д.4 лит.А
ПАО СБЕРБАНК Оплата Терминал: 26955670 MASTERCARD Сумма(РУБ): 1285.00 ОДОБРЕНО
ИНН 780210248907 РН ККТ 0005295491003350 ЗН ККТ 0010572592232 ФН 7380440903441803
Кассовый чек Бачок ГУР ГАЗЕЛЬ,СОБОЛЬ,ВАЛДАЙ 496.00*1 шт. =496.00 НДС 5%
ИТОГ =1285.00 СУММА НДС 5% =61.20 БЕЗНАЛИЧНЫМИ =1285.00
Индивидуальный предприниматель Гаврилушкин Андрей Иванович ФД 2962 ФП 1605237581 ПРИХОД"""
assert is_shop_receipt(CHEK) and total(CHEK) == '1285', total(CHEK)
assert kind(CHEK)[0] == 'receipt_shop', kind(CHEK)
assert not is_shop_receipt('Карточка предприятия ООО Ромашка ИНН 7805412063 р/с 40702810 БИК 044030786')
print('OK')
