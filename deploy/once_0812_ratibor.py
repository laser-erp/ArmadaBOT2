"""Разово 8.12: счёт №79 «Ратибора» (заказ №14) в боте был с чужим ИНН 300404320389 — платёж из банка не привязался,
бот считал счёт неоплаченным, хотя в «Платёжном календаре» — «Оплачено 27.11». ИНН — как в листе «Заказчики»
(6685207237); оплату отметит сверка с календарём (utils/pay_sync) — здесь же, сразу."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store  # noqa: E402

KEY = '20261126-154547-171'
d = bank_store.load('docs').get(KEY, {})
if d.get('bill_no') == '79' and d.get('inn') == '300404320389':
    bank_store.save_doc(KEY, inn='6685207237')
from utils.pay_sync import sync  # noqa: E402
print('Ратибор: ИНН исправлен; по календарю оплачены:', sync())
