"""30.11: реквизиты и почтовый адрес из заявки — в карточку; нет реквизитов — ничего не пишем; сохранённое не затираем."""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
saved = {}
bs = types.ModuleType('utils.bank_store')
bs.client = lambda inn: saved.get(inn, {})
bs.save_client = lambda inn, **ch: saved.setdefault(inn, {}).update(ch)
sys.modules['utils.bank_store'] = bs
import utils  # noqa: E402
utils.bank_store = bs
from utils import requisites  # noqa: E402
from utils.zayavka_req import remember  # noqa: E402

t = open(os.path.join(ROOT, 'tests', 'zayavki', 'geotech_pdf.txt'), encoding='utf-8').read()
assert requisites.company(t) == ('7807039055', 'ООО «ГЕОТЕХНОЛОГИЯ СПБ»')
got = remember(t, {'inn': '7807039055'})
c = saved['7807039055']
assert c['req']['bankName'] == 'СЕВЕРО-ЗАПАДНЫЙ БАНК ПАО СБЕРБАНК г. Санкт-Петербург', c['req']['bankName']
assert c['req']['legalAddress'].endswith('(комн.214)'), c['req']['legalAddress']
assert c['req']['accountId'] == '40702810255160157983/044030653'
assert 'Пушкарская, д.10' in c['post_address']
# заявка без реквизитов — ничего не пишем
assert remember('Заявка\nПогрузка: СПб\nИНН 7807039055', {'inn': '1234567890'}) == {} and '1234567890' not in saved
# поправленное админом не затираем
saved['7807039055']['req']['bankName'] = 'Сбербанк (поправил)'
remember(t, {'inn': '7807039055'})
assert saved['7807039055']['req']['bankName'] == 'Сбербанк (поправил)'
print('OK')

from utils.zayavka_req import lack_line  # noqa: E402
assert lack_line('7807039055').startswith('🏦'), lack_line('7807039055')  # у ГЕОТЕХНОЛОГИИ всё есть (почта — из заявки)
saved['5102'] = {'req': {'accountId': '1/2'}}
line = lack_line('5102', 'ООО Х')
assert 'юр. адрес' in line and 'КПП' in line and 'почтовый адрес' in line and 'карточку' in line, line
assert 'КПП' not in lack_line('510207541831', 'ИП Нечаев')  # у ИП КПП нет — не просим
assert 'без ИНН' in lack_line('')
print('OK нехватка')
