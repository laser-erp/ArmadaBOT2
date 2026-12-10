"""Разово 3.12 (Евгений, скрин 11:17): вопросы «на какую дату запланирована оплата» по разным заказчикам ушли на
адрес «Ракеты» (бот брал «недавно писал», если адреса заказа не знал). Исправлено в utils/pay_ask.send.
Здесь: 1) у этих писем убираем привязку к рейсам — ответ «Ракеты» не запишет чужие даты оплаты;
2) снимаем отметку «спросили» — бот спросит заново по правильному адресу или скажет «не знаю почту»."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store  # noqa: E402

WRONG = 'mail.raketa@yandex.ru'
sent, asks, keys = bank_store.load('mail_sent'), bank_store.load('pay_ask'), set()
for mid, s in sent.items():
    if s.get('pay_kind') and str(s.get('to', '')).lower() == WRONG:
        keys |= {k for k in str(s.get('pay_ask_row', '')).split(',') if k}
        for f in ('pay_ask_row', 'pay_kind', 'pay_items'):
            s.pop(f, None)
        s['pay_wrong'] = '3.12: ушло не тому адресату'
for k in keys:
    asks.pop(k, None)
bank_store.save('mail_sent', sent)
bank_store.save('pay_ask', asks)
print(f'Письма о дате оплаты на {WRONG}: отвязано, рейсов снова к вопросу: {len(keys)} ({", ".join(sorted(keys))})')
