"""15.12: один экземпляр бота — второй тихо выходит (иначе watchdog+обновление = TerminatedByOtherGetUpdates,
обновление откатывалось). Запуск: python tests/test_single_instance.py"""
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(tempfile.mkdtemp(), 'inst.lock')
HOLD = ('import sys, time; sys.path.insert(0, %r); from utils import single_instance as s; '
        'assert s.acquire(wait=2); print("HELD", flush=True); time.sleep(8)' % ROOT)
TRY = ('import sys; sys.path.insert(0, %r); from utils import single_instance as s; '
       'print("GOT" if s.acquire(wait=1) else "BUSY")' % ROOT)
env = dict(os.environ, ARMADABOT_LOCK=LOCK)
p = subprocess.Popen([sys.executable, '-c', HOLD], stdout=subprocess.PIPE, env=env, text=True)
assert p.stdout.readline().strip() == 'HELD', 'первый не взял замок'
r = subprocess.run([sys.executable, '-c', TRY], capture_output=True, env=env, text=True)
assert r.stdout.strip() == 'BUSY', r.stdout + r.stderr
p.terminate(); p.wait(timeout=10)
r = subprocess.run([sys.executable, '-c', TRY], capture_output=True, env=env, text=True)
assert r.stdout.strip() == 'GOT', r.stdout + r.stderr
print('test_single_instance: OK')
