import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from maxbot import backlog  # noqa: E402

tmp = tempfile.mkdtemp()
backlog.PATH, backlog.DIR = os.path.join(tmp, 'b.json'), os.path.join(tmp, 'b')
assert backlog.transient('⏳ Думаю…') and backlog.transient(' ⏳ Обновляю.') and not backlog.transient('Срок ⏳ идёт')
backlog.add(1, 'tg', 'sendMessage', {'text': '⏳ Думаю…'}, None)
backlog.add(1, 'tg', 'sendMessage', {'text': 'Оплачен счёт №77'}, None)
assert backlog.pending(1, 'tg') == 1                     # «Думаю…» в очередь не попало
backlog.add(1, 'tg', 'sendMessage', {'text': 'ok'}, None)
q = backlog._load()['1:tg']
q.insert(0, {'ts': q[0]['ts'], 'method': 'sendmessage', 'text': '⏳ Старое', 'mode': None})   # уже лежало до правки
backlog._save({'1:tg': q})
got = backlog._take(1, 'tg')
assert [i['text'] for i in got] == ['Оплачен счёт №77', 'ok'], got
print('ok')
