"""1.12: замер входа в почту по шагам — строка в файле, свод со сбоями."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import mail_probe as mp  # noqa: E402

mp.FILE = os.path.join(tempfile.mkdtemp(), 'p.csv')
p = mp.Probe('mail.x', 'info@x')
with p.step('dns'):
    pass
try:
    with p.step('ssl993'):
        raise TimeoutError('timed out')
except TimeoutError:
    pass
p.save()
q = mp.Probe('mail.x', 'buh@x')
with q.step('login'):
    pass
q.save()
line = open(mp.FILE, encoding='utf-8').read().splitlines()[0]
assert line.endswith(';ssl993:TimeoutError') and 'dns:0.0s ssl993:0.0s:TimeoutError' in line, line
s = mp.summary()
assert s.startswith('Входов: 2, сбоев: 1') and 'info@x: ssl993:TimeoutError' in s, s
print('OK')
