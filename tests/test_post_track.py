"""1.12: трек Почты — вручено → дата в G календаря, принято → F (если пусто). Без сети."""
import os
import re
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.modules.setdefault('config', types.SimpleNamespace())
from utils import post_track as pt  # noqa: E402

XML = ('<S:Envelope><S:Body><ns7:getOperationHistoryResponse><ns3:OperationHistoryData>'
       '<ns3:historyRecord><ns3:OperationParameters><ns3:OperType><ns3:Id>1</ns3:Id><ns3:Name>Приём</ns3:Name>'
       '</ns3:OperType><ns3:OperDate>2026-11-23T15:10:00.000+03:00</ns3:OperDate></ns3:OperationParameters></ns3:historyRecord>'
       '<ns3:historyRecord><ns3:OperationParameters><ns3:OperType><ns3:Id>2</ns3:Id><ns3:Name>Вручение</ns3:Name>'
       '</ns3:OperType><ns3:OperDate>2026-11-27T11:02:00.000+03:00</ns3:OperDate></ns3:OperationParameters></ns3:historyRecord>'
       '</ns3:OperationHistoryData></ns7:getOperationHistoryResponse></S:Body></S:Envelope>')


class R:
    text = XML

    def raise_for_status(self):
        pass


sys.modules['requests'] = types.SimpleNamespace(post=lambda *a, **k: R())
ops = pt._soap('80515927808845', 'l', 'p')
assert pt.dates(ops) == ('2026-11-23', '2026-11-27'), ops

puts = []
ws = types.SimpleNamespace(get_all_values=lambda: [[]] * 7 + [
    ['1', '18.11.2026', 'ООО «Альт»', '8 130 ₽', '', '23.11.2026', '', '', '', '', '', '793', '80515927808845'],
    ['1', '25.11.2026', 'ИП Лунев', '8 000 ₽', '', '', '26.11.2026', '', '', '', '', '806', '19435556025869'],
    ['1', '23.11.2026', 'ООО ЛП', '6 000 ₽', '', '23.11.2026', '', '', '', '', '', '801', 'ЭДО (не почта)']])
pc = types.SimpleNamespace(FIRST=8, _ws=lambda: ws, put=lambda row, what, v: puts.append((row, what, v)))
sys.modules['gs.pay_calendar'] = pc
import gs  # noqa: E402
gs.pay_calendar = pc
pt.history = lambda t: ops
import tempfile  # noqa: E402
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
out = pt.check()
assert puts == [(8, 'got', '2026-11-27')], puts  # F уже есть; у Лунева G есть; ЭДО — не трек
assert any('вручено 27.11.2026' in x for x in out), out
# 7.12: первый статус «в пути» → предложение отправить трек заказчику (один раз), а не обычная строка
ws.get_all_values = lambda: [[]] * 7 + [['1', '02.12.2026', 'ООО «ГЕОТЕХНОЛОГИЯ»', '8 400 ₽', '', '03.12.2026', '', '', '', '', '', '817', '80204028171025']]
# 16.12: первый статус «в пути» (принято) → предложить трек; «прибыло в отделение» теперь само письмо заказчику (ARRIVES)
pt.history = lambda t: [(1, '2026-12-06', 'Принято в отделении связи')]
out = pt.check()
assert out == [] and pt.take_offers() == [(8, 'ООО «ГЕОТЕХНОЛОГИЯ»', '80204028171025', 'Принято в отделении связи')], out
pt.history = lambda t: [(1, '2026-12-06', 'Принято в отделении связи'), (0, '2026-12-14', 'Ожидает адресата в месте вручения')]
out = pt.check()
assert out == [] and pt.take_arrives() == [(8, 'ООО «ГЕОТЕХНОЛОГИЯ»', '80204028171025', 'Ожидает адресата в месте вручения')], out
out = pt.check()  # повторно — не дублируем
assert pt.take_arrives() == [], out
pt.history = lambda t: [(1, '2026-12-06', 'Неудачная попытка вручения')]
out = pt.check()
assert pt.take_offers() == [] and 'Неудачная попытка' in out[0], out  # второй статус — обычное сообщение
# 16.12 (аудит 1.4/2.9): «Вручение разрешено» — ещё не вручено и не «прибыло»; SENT — только Принято/Приём
assert not re.search(pt.ARRIVE, 'Вручение разрешено') and not re.search(pt.GOT, 'Вручение разрешено')
assert re.search(pt.ARRIVE, 'Прибыло в место вручения') and re.search(pt.ARRIVE, 'Ожидает адресата в месте вручения')
assert re.search(pt.SENT, 'Принято в отделении связи') and re.search(pt.SENT, 'Приём')
assert not re.search(pt.SENT, 'Покинуло место приема') and not re.search(pt.SENT, 'Прибыло в место вручения')
assert not re.search(pt.SENT, 'Неудачная попытка вручения') and not re.search(pt.SENT, 'Получено')
print('OK')
