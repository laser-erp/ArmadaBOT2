"""Сверка с банком: чек 460 ₽ «Жидкость стеклоомывателя» из АЗК уже загружен в бот — не спрашивать как топливо.
Запуск: python tests/test_fuel_bank_receipt.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.fuel_bank import receipt_info, receipt_match  # noqa: E402

BANK = {
    'id': 'cbs-tb;2749155246;1|cbs-tb-92-5546430312|2026-12-17',
    'amount': 460.0,
    'date': '2026-12-17',
    'purpose': 'Покупка товара(Терминал:RNAZK 402 PRIDOROZHNAI,дата операции:16/12/2026 14:50(МСК),на сумму:460 RUB)',
}
CTX = {'20261216-145330-406': {
    'name': 'Жидкость стеклоомывателя -10, 3,5 л',
    'sum': 460,
    'supplier': 'АЗК 402 «Придорожная»',
    'date': '16.12.2026 14:50',
}}
assert receipt_match(BANK, CTX), 'чек стеклоомывателя должен закрывать вопрос по банку'
assert receipt_info(BANK, CTX)['name'].startswith('Жидкость')
FUEL_CTX = {'x': {'name': 'Бензин АИ-95, 40 л', 'sum': 460, 'date': '16.12.2026 14:50'}}
assert not receipt_match(BANK, FUEL_CTX), 'топливный чек не должен скрывать сверку топлива'
assert not receipt_match(BANK, {'x': {'name': 'Жидкость стеклоомывателя', 'sum': 500, 'date': '16.12.2026 14:50'}})
CAR_CTX = {'x': {'name': 'Жидкость стеклоомывателя', 'sum': 460, 'date': '16.12.2026 14:50', 'car': 'М277НО198'}}
assert receipt_info(BANK, CAR_CTX)['car'] == 'М277НО198'
print('ok: чек стеклоомывателя закрывает вопрос банка; топливный чек — нет')
