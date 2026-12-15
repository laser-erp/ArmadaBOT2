"""15.12: watchdog в cron запускается из /root/armada-bot/watchdog.sh (не из git), а обновление кладёт новую версию
только в deploy/watchdog.sh — из-за этого правка «не мешать обновлению» не доехала бы. Копируем deploy/watchdog.sh → root.
Запускается один раз при обновлении бота."""
import os
import shutil
import stat
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

if __name__ == '__main__':
    src = os.path.join(ROOT, 'deploy', 'watchdog.sh')
    dst = os.path.join(ROOT, 'watchdog.sh')
    shutil.copyfile(src, dst)
    os.chmod(dst, os.stat(dst).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print('watchdog.sh обновлён из deploy/watchdog.sh')
