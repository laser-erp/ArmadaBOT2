"""16.12 (Евгений: «а бот сам из чека не может читать? нужно вписывать что купил?»):
utils/shop_receipt.parse — что куплено, сумма, продавец/АЗК, дата (нейросеть + правила); контекст чека.
Запуск: python tests/test_shop_receipt.py"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types = __import__('types')
c = types.ModuleType('config')
c.__dict__.update(admin=[1], GS_macros='', GS_table='', YANDEX_API_KEY='', YANDEX_FOLDER='')
sys.modules['config'] = c
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import shop_receipt as sr  # noqa: E402
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()

# реальный текст OCR чека 16.12 (АЗК 402 «Придорожная», стеклоомыватель)
OCR = """000 “РН-Северо-запад” АЗК 402
01046(17066983849 Кассовый чек
ШТ. =460.00
KVOKOCTb CTEKNOON. РИ саг -10 3,5 Л дой-пак
x
НДС 2% CH 9506 “a
ЖИДКОСТЬ СТЕКЛОМ. О
Банковская карта - 460.0
итог _ ~=460.00
СУММА НДС 222 -82.95
БЕЗНАЛИЧНЫМИ =460 .00
КАССИР: БолЬШакова Елена Александровна
000 “РН-Северо-Запад"
194292, Г.Санкт-Петервург, Придорожная аллея, 24 д., A питера
Место PaCYeTOB ARK 402
ИНН 76199087502
ПРИХОА
16.12.26 14:50"""
assert sr.is_shop_receipt(OCR)
assert sr.total_num(OCR) == 460 and sr.total(OCR) == '460', (sr.total_num(OCR), sr.total(OCR))
assert sr.total_num('ИТОГ =1285.00') == 1285 and sr.total_num('ИТОГО 1 250,50') == 1250.5
assert sr.total('ИТОГ =1285.00') == '1285' and sr.total('нет суммы') == '' and sr.total_num('нет суммы') == 0
assert 'АЗК 402' in sr._rule_supplier(OCR) and 'РН-Северо' in sr._rule_supplier(OCR), sr._rule_supplier(OCR)
assert sr._rule_date(OCR) == '16.12.2026 14:50', sr._rule_date(OCR)

# без нейросети — правила дают имя/сумму/где/дату
sr._llm = lambda text: {}
p = sr.parse(OCR)
assert p['sum'] == 460 and p['name'] and p['supplier'] and p['date'] == '16.12.2026 14:50', p

# с нейросетью — её ответ главнее (исправляет «KVOKOCTb…»)
sr._llm = lambda text: {'name': 'Жидкость стеклоомывателя -10, 3,5 л', 'sum': '460.00',
                        'supplier': 'АЗК 402 «Придорожная», ООО «РН-Северо-Запад»', 'date': '16.12.2026 14:50'}
p = sr.parse(OCR)
assert p == {'name': 'Жидкость стеклоомывателя -10, 3,5 л', 'sum': 460,
             'supplier': 'АЗК 402 «Придорожная», ООО «РН-Северо-Запад»', 'date': '16.12.2026 14:50'}, p

# контекст: по id и последний для админа
rec = sr.save_ctx('z1', {'name': 'Жидкость', 'sum': 460, 'supplier': 'АЗК', 'date': '', 'src': '/tmp/x.jpg'}, uid=1)
assert sr.get_ctx('z1')['sum'] == 460
assert sr.last_ctx(1)['name'] == 'Жидкость'
assert sr.last_ctx(2) is None
print('ok: чек разбирается (сумма/что/где/дата), контекст чека запоминается')
