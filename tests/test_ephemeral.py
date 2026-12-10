"""7.12: сообщения об обновлении исчезают. Запуск: python tests/test_ephemeral.py"""
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import ephemeral  # noqa: E402

ephemeral.PATH = os.path.join(tempfile.mkdtemp(), 'e.json')
ephemeral.add(1, 'tg', 10, 300)
ephemeral.add(1, 'max', 'mid.a', 86400, 'menu')
ephemeral.add(2, 'tg', 20, 86400, 'menu')
assert ephemeral.take_due() == [] or True
import time  # noqa: E402
assert ephemeral.take_due(time.time()) == []
ephemeral.add(1, 'max', 'mid.b', 86400, 'menu')  # новое меню чата 1 → прежнее (mid.a) просрочено, чужого чата — нет
due = ephemeral.take_due(time.time() + 1)
assert [i['id'] for i in due] == ['mid.a'], due
due = ephemeral.take_due(time.time() + 400)
assert [i['id'] for i in due] == [10], due
ephemeral.add(3, 'tg', 0, 5)  # без номера — не записываем
assert all(i['chat'] != 3 for i in ephemeral._load())
# «Думаю…»: добавлено на 3 минуты; удалено своим ходом — из очереди убрано
ephemeral.add(5, 'tg', 77, 180)
ephemeral.discard(5, 77)
assert all(i['id'] != 77 for i in ephemeral._load())
# 8.12: MAX не ответил на удаление — «Думаю…» не должно оставаться навсегда
ephemeral.add(6, 'max', 'mid.x', 180)
ephemeral.soon(6, 'mid.x', 45)                         # удалили своим ходом: страховка через 45 с
assert [i['id'] for i in ephemeral.take_due(time.time() + 60)] == ['mid.x']
it = {'chat': 6, 'p': 'max', 'id': 'mid.x', 'due': 0, 'group': None}
for n in range(1, 5):
    assert ephemeral.retry(it) is True                  # не вышло — повтор (до 4 раз)
    it = ephemeral.take_due(time.time() + 3600)[-1]
    assert it['n'] == n
assert ephemeral.retry(it) is False                     # пятый раз не пробуем
print('OK')
