"""11.12: на кнопках «кому отправить» — названия фирм, а не «=?utf-8?b?…?=» и не полные формы.
Запуск: python tests/test_firm_labels.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.firm import clean, label, short_firm  # noqa: E402

# 1. закодированный заголовок письма разбирается
enc = '=?utf-8?b?0JzQuNGA0L7QvdGH0YPQuiDQmtC+0L3RgdGC0LDQvdGC0LjQvSDQntC70LXQs9C+0LLQuNGH?='
assert clean(enc) == 'Мирончук Константин Олегович', clean(enc)
assert clean('Иван <i@a.ru>') == 'Иван <i@a.ru>'
assert clean('  два   слова ') == 'два слова'

# 2. полные организационно-правовые формы сокращаются
assert short_firm('Индивидуальный предприниматель Мирончук Константин Олегович') == 'ИП Мирончук К.О.'
assert short_firm('Общество с ограниченной ответственностью «АРМАДА»') == 'ООО «АРМАДА»'
assert short_firm('Общество с ограниченной ответственностью «РАТИБОР') == 'ООО «РАТИБОР»'
assert len(short_firm('Публичное акционерное общество «Очень длинное название организации»')) <= 32

# 2а. в карточке только «ООО» без названия — подписываем адресом, а не «ООО»
assert label('Общество с ограниченной ответственностью', 'mgd@gruzovozkin.pro') == 'mgd@gruzovozkin.pro'
assert label('ООО', 'a@b.ru') == 'a@b.ru'
assert label('ИП', 'i@b.ru') == 'i@b.ru'
assert label('ООО ПКФ «Метпром-Урал»', 'logo1@pkfmetprom.ru') == 'ООО ПКФ «Метпром-Урал»'
assert label('', 'irina@altlines.ru') == 'irina@altlines.ru'

# 3. адрес, который после разбора не содержит «@», не считается адресом
sto = clean(enc).strip().lower()
assert '@' not in sto   # именно такие строки options() теперь пропускает
print('ok: заголовки разбираются, фирмы сокращаются')
