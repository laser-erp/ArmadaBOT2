"""Логин и пароль API Почты России → config.py на сервере (Евгений 1.12: «давай настроим почту России api»).
Запуск на сервере (Termius):  cd /root/armada-bot && venv/bin/python deploy/set_pochta.py
Пароль вводится скрыто, в чат и в git не попадает. Сразу проверяет: запрос по треку «Ракеты» 19435556026880.
Перезапуск бота не нужен — бот перечитывает config.py сам (раз в 5 минут, при проверке почты)."""
import getpass
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(ROOT, 'config.py')
sys.path.insert(0, ROOT)


def put(text, name, value):
    line = f'{name} = {value!r}'
    if re.search(rf'(?m)^{name}\s*=.*$', text):
        return re.sub(rf'(?m)^{name}\s*=.*$', lambda m: line, text)
    return text.rstrip('\n') + '\n' + line + '\n'


def main():
    login = input('Логин API Почты (tracking.pochta.ru → Доступ к API): ').strip()
    password = getpass.getpass('Пароль API (не видно при вводе): ').strip()
    if not login or not password:
        print('Пусто — ничего не меняю.')
        return
    from utils import post_track
    try:
        ops = post_track._soap('19435556026880', login, password)
    except Exception as e:
        print(f'❌ Почта не приняла логин/пароль: {str(e)[:200]}\nВ config.py ничего не записал.')
        return
    with open(CFG, encoding='utf-8') as f:
        text = f.read()
    with open(CFG + '.bak-pochta', 'w', encoding='utf-8') as f:
        f.write(text)  # копия перед правкой
    text = put(put(text, 'POCHTA_LOGIN', login), 'POCHTA_PASSWORD', password)
    with open(CFG, 'w', encoding='utf-8') as f:
        f.write(text)
    print(f'✅ Записал в config.py. Проверка трека «Ракеты»: операций {len(ops)}'
          + (f', последняя: {ops[-1][1]} {ops[-1][2]}' if ops else ' (письмо ещё не обработано — это нормально)'))


if __name__ == '__main__':
    main()
