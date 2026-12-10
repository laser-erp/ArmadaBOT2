"""1.12: «Выехал» — водителю адрес загрузки, время и контакт (без выгрузки)."""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import importlib.util  # noqa: E402  — по пути, минуя handlers/user/__init__
_p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'handlers', 'user', 'zayavka_link.py')
_s = importlib.util.spec_from_file_location('zayavka_link', _p)
zl = importlib.util.module_from_spec(_s)
_s.loader.exec_module(zl)

t = zl.load_text({'date': '01.12.2026', 'time': '09:00', 'load': 'Бульвар Головнина 11', 'load_contact': 'Евгений, +7 (915) 528-43-48',
                  'unload': 'Ольгинская дорога д.2'}, ['пропуск на въезд'])
assert t.startswith('🚛 Едем на загрузку:\n📅 01.12.2026 09:00\n📍 Загрузка: Бульвар Головнина 11\n📞 Контакт на загрузке: Евгений'), t
assert 'Ольгинская' not in t and '• пропуск на въезд' in t
print('OK')
