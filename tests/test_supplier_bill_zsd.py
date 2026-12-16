"""16.12 (ЗСД, счёт 0836804-KT001): «за " НЕОБХОДИМО» в назначении + «НДС не нашёл» + файл счёта для просмотра.
Проверяем: what/purpose берут текст из приписки «…НЕОБХОДИМО УКАЗЫВАТЬ: "…"», НДС 22% находится,
файл счёта сохраняется в files/bills и пишется в запись. Запуск: python tests/test_supplier_bill_zsd.py"""
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from utils import supplier_bills as sb, supplier_bill_purpose as bp  # noqa: E402

tmp = tempfile.mkdtemp()
sb.bank_store.BASE = tmp
sb.BILLS_DIR = os.path.join(tmp, 'bills')
text = open(os.path.join(ROOT, 'tests', 'supplier_bills', 'zsd_0836804.txt'), encoding='utf-8').read()

got = sb.parse(text)
assert got.get('no') == '0836804-KT001', got
assert got.get('nds') == '540,98', got
assert got.get('sum') == '3000.00', got

w = bp.what(text)
assert 'необходимо' not in w.lower(), w
assert 'ПОПОЛНЕНИЕ ЛИЦЕВОГО СЧЕТА КЛИЕНТА ПО ДОГОВОРУ' in w.upper(), w
assert '0836804-KT001' in w, w

p = bp.purpose({'no': '0836804-KT001', 'date': '08.12.2026', 'what': w, 'nds': '540,98'})
assert 'НЕОБХОДИМО' not in p.upper(), p
assert '0836804-KT001' in p and '540,98' in p, p
assert 'за пополнение лицевого счета' in p.lower(), p

# старый кривой what («" НЕОБХОДИМО») больше не попадает в назначение — запасной вариант из темы письма
p2 = bp.purpose({'no': '1', 'date': '08.12.2026', 'what': '" НЕОБХОДИМО', 'subject': 'Счет на оплату проезда по ЗСД'})
assert 'необходимо' not in p2.lower() and 'проезд' in p2.lower(), p2

# файл счёта сохраняется в files/bills и пишется в запись
pdf = os.path.join(tmp, 'src_invoice.pdf')
open(pdf, 'wb').write(b'%PDF-1.4 test')
bid = sb.new({'from': 'cabinet@nch-spb.ru', 'subject': 'Счет на оплату проезда по ЗСД',
              'files': [('document_25_103_3939841.pdf', pdf)]},
             {'who': 'ЗСД', 'sum': '3000.00', 'due': ''}, text)
assert bid, 'счёт должен завестись'
rec = sb.get(bid)
assert rec.get('files') and os.path.exists(rec['files'][0]['path']), rec.get('files')
assert rec.get('nds') == '540,98' and rec.get('no') == '0836804-KT001', rec
assert 'необходимо' not in (rec.get('what') or '').lower(), rec.get('what')

# повторное письмо по тому же счёту — тот же id, файл на месте
bid2 = sb.new({'from': 'cabinet@nch-spb.ru', 'subject': 'Счет на оплату проезда по ЗСД',
               'files': [('document_25_103_3939841.pdf', pdf)]},
              {'who': 'ЗСД', 'sum': '3000.00', 'due': ''}, text)
assert bid2 == bid, (bid, bid2)
assert sb.get(bid).get('files'), 'файл счёта должен остаться'
print('ok: ЗСД — назначение без «НЕОБХОДИМО», НДС 22% найден, файл счёта сохраняется')
