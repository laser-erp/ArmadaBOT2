"""11.12: карточка заказа — все действия в одном месте, сделанные шаги кнопок не дают.
Запуск: python tests/test_order_card.py"""
import os
import sys
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
import tempfile  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()  # отметки ЭДО/ЭТрН — в свой каталог, живые файлы не трогаем

from handlers.admin import order_card as oc  # noqa: E402


class Track:
    def __init__(self, status='unpay', tid=24):
        self.id, self.status = tid, status
        self.time, self.track, self.customer = '11.12.2026', 'СПб → СПб', ''


def cbs(m):
    return [b.callback_data for row in m.inline_keyboard for b in row]


def st(cash=False, sent='', scans='', paid='', got=''):
    return {'cash': cash, 'sent': sent, 'scans': scans, 'paid': paid, 'got': got, 'cond': '', 'status': '', 'track': ''}


# 1. закрыт, не рассчитан, документов нет — есть «Рассчитать» и «Счёт и акт»
k = cbs(oc.keys(Track(), '20261211-164146-669', {}, st(), None, True))
assert 'conorder_24' in k and 'bk_2_20261211-164146-669' in k, k
assert not any(x.startswith('bkm_') for x in k), k

# 2. рассчитан, счёт выставлен, не отправлен — расчёт и «Счёт» ушли, появилась отправка
k = cbs(oc.keys(Track('payment'), 'K', {'bill': 81, 'bill_no': '81'}, st(), None, True))
assert 'conorder_24' not in k and 'bk_b_K' not in k, k   # счёт есть — кнопки «Счёт» нет
assert 'bk_a_K' in k, k                                    # акта ещё нет — кнопка «Акт» есть
assert 'bkm_K' in k and 'prn_24' in k and 'update_track_24' in k, k

# 3. всё сделано — остались только печать, письмо и правка
k = cbs(oc.keys(Track('payment'), 'K', {'bill': 81, 'act': 82}, st(sent='12.12', paid='15.12'), None, True))
assert not any(x.startswith(('bk_', 'bkm_', 'conorder')) for x in k), k
assert 'prn_24' in k and 'pl_24' in k and 'update_track_24' in k, k

# 4. наличные — счёт и акт не предлагаются
k = cbs(oc.keys(Track('payment'), 'K', {}, st(cash=True), None, True))
assert not any(x.startswith('bk_') for x in k), k

# 5. заявка не подписана — кнопка подписи есть (с номером заявки на конце)
k = cbs(oc.keys(Track('payment'), 'K', {'bill': 1}, st(), '20261211-164146-669', False))
assert any(x.startswith('zv_sign') for x in k), k
# подписана — кнопки нет
k = cbs(oc.keys(Track('payment'), 'K', {'bill': 1}, st(), '20261211-164146-669', True))
assert not any(x.startswith('zv_sign') for x in k), k

# 6. строка шагов: ✔ по сделанному
t = oc.marks(Track('payment'), {'bill': 1, 'act': 2}, st(sent='12.12', paid='15.12'))
assert t.startswith('Шаги: ✔ рассчитан') and '✔ счёт' in t and '✔ оплачено 15.12' in t, t
t = oc.marks(Track('payment'), {'bill': 1, 'act': 2}, st(sent='12.12', got='14.12'), paper='handed')
assert '✔ получены' in t and '• получены' not in t, t
assert t.count('получен') == 1, t   # 11.12: «получены» в шапке один раз, без дубля
t = oc.marks(Track('payment'), {'bill': 1, 'act': 2}, st(scans='11.12 → a@b.ru'))
assert '✔ отправлены на e-mail' in t and 'оригиналы' not in t, t   # бумаг нет — шага оригиналов нет
t = oc.marks(Track('unpay'), {}, st())
assert '• рассчитать' in t and '• счёт' in t and '• акт' in t, t

# 7. трек есть, заказчику не отправлен — кнопка в карточке; отправлен — кнопки нет
k = cbs(oc.keys(Track('payment'), 'K', {'bill': 1}, st(), None, True, '80204028171063', False))
assert 'tkq_24' in k, k
k = cbs(oc.keys(Track('payment'), 'K', {'bill': 1}, st(), None, True, '80204028171063', True))
assert 'tkq_24' not in k, k
k = cbs(oc.keys(Track('payment'), 'K', {'bill': 1}, st(), None, True, '', True))
assert 'tkq_24' not in k, k
# трек отправлен и виден в календаре («Заказчику по e-mail») — тоже молчим
k = cbs(oc.keys(Track('payment'), 'K', {'bill': 1}, st(scans='11.12 трек 802… → a@b.ru'), None, True, '80204028171063', True))
assert 'tkq_24' not in k, k

# 8а. письмо ушло (scans), но дата отправки в календаре не отмечена → «Документы отправлены»
k = cbs(oc.keys(Track('payment'), 'K', {'bill': 1, 'act': 2}, st(scans='11.12 счёт и акт → a@b.ru'),
                None, True))
assert 'bkp_k_K' not in k and 'bkm_K' not in k, k   # e-mail ушёл, бумаг нет — обеих кнопок нет
# 8. после отправки видны следующие шаги: оригиналы, получение, оплата
k = cbs(oc.keys(Track('payment'), 'K', {'bill': 1, 'act': 2}, st(scans='11.12 → a@b.ru'), None, True,
                paper='ready'))
assert 'plh_24' in k and 'bkp_k_K~sent' in k and 'bk_check' in k, k  # 16.12: в callback явное действие
# 9. всё получено и оплачено — этих кнопок уже нет
k = cbs(oc.keys(Track('payment'), 'K', {'bill': 1, 'act': 2}, st(sent='12.12', got='14.12', paid='15.12'),
                None, True))
assert not any(x in k for x in ('plh_24', 'bkp_k_K', 'bk_check')), k
# 10. шаги в тексте: оригиналы/оплата
t = oc.marks(Track('payment'), {'bill': 1}, st(sent='12.12'), paper='ready')
assert '• оригиналы подготовлены' in t and '• оплата' in t, t
t = oc.marks(Track('payment'), {'bill': 1}, st(sent='12.12'), paper='handed')
assert '✔ оригиналы сданы' in t and 'подготовлены' not in t, t
t = oc.marks(Track('payment'), {'bill': 1}, st(sent='12.12'))  # бумаги не нужны — шага нет
assert 'оригиналы' not in t, t
t = oc.marks(Track('payment'), {'bill': 1}, st(sent='12.12', got='14.12', paid='15.12'), paper='handed')
assert '✔ получены' in t and '✔ оригиналы сданы' in t and '✔ оплачено 15.12' in t, t

# 11. ЭДО и ЭТрН: пока не отмечены — кнопки есть, в шапке «•»
k = cbs(oc.keys(Track('payment'), 'K', {'bill': 1, 'act': 2}, st(scans='11.12 → a@b.ru'), None, True))
assert 'oed_24' in k and 'oeo_24' in k, k   # ЭТрН оформляет грузоотправитель — нам только подпись
t = oc.marks(Track('payment'), {'bill': 1, 'act': 2}, st(scans='11.12 → a@b.ru'))
assert '• ЭТрН не подписана' in t and '✔ отправлены на e-mail' in t, t
# 12. отметили ЭДО и ЭТрН — кнопка «подписана», в шапке «не подписана»
oc.mark(24, 'edo')
oc.mark(24, 'etrn')
k = cbs(oc.keys(Track('payment'), 'K', {'bill': 1, 'act': 2}, st(), None, True))
assert 'oed_24' not in k and 'oeo_24' in k, k
t = oc.marks(Track('payment'), {'bill': 1, 'act': 2}, st())
assert '✔ счёт и акт — ЭДО' in t and '• ЭТрН не подписана' in t, t
oc.mark(24, 'etrn_ok')
k = cbs(oc.keys(Track('payment'), 'K', {'bill': 1, 'act': 2}, st(), None, True))
assert 'oeo_24' not in k, k
t = oc.marks(Track('payment'), {'bill': 1, 'act': 2}, st())
assert '✔ ЭТрН подписана' in t, t
# 13. отметки хранятся по заказу
assert oc.mark_of(24, 'edo') and not oc.mark_of(99, 'edo')

print('ok: карточка заказа показывает только несделанные шаги, сделанное — ✔ в тексте')
