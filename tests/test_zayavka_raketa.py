"""1.12: заявка ООО «Ракета» №01/12-2026-3 — время 12:00 (не «01:12» из даты), заказчик без адреса, «Выгрузка до 17:00:».
Текст обезличен (данные водителя): tests/zayavki/raketa_pdf.txt. Запуск: python3 tests/test_zayavka_raketa.py"""
import datetime
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.modules.setdefault('config', types.SimpleNamespace())
from utils.zayavka_fields import parse  # noqa: E402

got = parse(open(os.path.join(ROOT, 'tests', 'zayavki', 'raketa_pdf.txt'), encoding='utf-8').read())
WANT = dict(date=datetime.date(2026, 12, 1), time='12:00', customer='ООО «Ракета»', inn='9713019667', price=7500,
            load='Л.О. Всеволожский р-н Куйвозовское с.п. дер.Екатериновка, ул.Заболонского',
            unload='г.Санкт-Петербург, Новгородская ул., точный адрес и контакт дадут', car='М277НО198')
bad = [f'{k}: ждали {v!r}, получили {got[k]!r}' for k, v in WANT.items() if got[k] != v]
assert not bad, '\n'.join(bad)
print('OK')
