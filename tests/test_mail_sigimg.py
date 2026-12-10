import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from utils.mail_sigimg import strip, with_body

d = tempfile.mkdtemp()


def mk(name, n):
    p = os.path.join(d, name)
    open(p, 'wb').write(b'x' * n)
    return (name, p)


L = {'files': [mk('image001.png', 5), mk('zayavka.pdf', 500000), mk('logo.JPG', 5), mk('GicCYOM4fiZxw90j.jpg', 14917),
               mk('STS.jpeg', 900000)], 'body': 'Добрый день!\n\n\n\nЗа возврат снимают деньги'}
assert [f[0] for f in strip(L)['files']] == ['zayavka.pdf', 'STS.jpeg'], L
assert with_body(L, '📎 a') == '📎 a\n\n✉️ Добрый день!\n\nЗа возврат снимают деньги'
assert with_body({'body': ''}, '📎 a') == '📎 a'
print('OK')
