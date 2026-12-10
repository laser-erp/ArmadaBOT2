"""Проба токена API трекинга Почты вручную (Termius), если письмо с настройками не пришло на info@/buh@.
Запуск:  cd /root/armada-bot && venv/bin/python deploy/probe_pochta_token.py   (токен — скрытым вводом)."""
import getpass
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if __name__ == '__main__':
    from utils import pochta_token as pt
    token = getpass.getpass('Токен API Трекинга (не видно при вводе): ').strip()
    if token:
        good = pt.probe(token)
        pt.save(token=token, mode=good)
        print(f'✅ Почта отвечает ({good}).' if good else '⚠️ Почта не приняла запрос — ответы сохранил для Claude.')
