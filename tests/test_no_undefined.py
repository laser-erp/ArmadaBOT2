"""1.12: «Не отправилось: name 'company' is not defined» — ловим неопределённые имена во всём коде до выкладки
(pyflakes; на сервере его может не быть — тогда пропуск)."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:
    import pyflakes  # noqa: F401
except ImportError:
    print('OK (pyflakes не установлен — пропуск)')
    raise SystemExit(0)
files = subprocess.run(['git', 'ls-files', '*.py'], cwd=ROOT, capture_output=True, text=True).stdout.split()
out = subprocess.run([sys.executable, '-m', 'pyflakes', *files], cwd=ROOT, capture_output=True, text=True).stdout
bad = [line for line in out.splitlines() if "undefined name '" in line]
assert not bad, '\n'.join(bad)
print('OK')
