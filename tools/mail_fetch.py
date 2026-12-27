"""Чтение ящика в ОТДЕЛЬНОМ процессе (14.12): если разбор какого-то письма подвесит процесс,
родитель убьёт его по таймауту и бот продолжит работать.

Запуск: python -u tools/mail_fetch.py <user> <folder> <last_uid|''>
stderr — строки «UID <n>» перед каждым письмом; stdout — JSON {"last": n, "letters": [...]}."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from utils import mailbox  # noqa: E402


def main():
    user, folder, last_arg = sys.argv[1], sys.argv[2], sys.argv[3]
    imap_folder = sys.argv[4] if len(sys.argv) > 4 else 'INBOX'
    last_uid = None if last_arg in ('', 'None') else int(last_arg)
    boxes = [b for b in mailbox.boxes() if b[1] == user]
    if not boxes:
        print(json.dumps({'error': f'ящик {user} не настроен'}, ensure_ascii=False))
        return

    def on_uid(uid):
        print(f'UID {uid}', file=sys.stderr, flush=True)

    stats = {}
    last, letters = mailbox.fetch_new(last_uid, folder, boxes[0], on_uid=on_uid, imap_folder=imap_folder, stats=stats)
    print(json.dumps({'last': last, 'letters': letters, 'stats': stats}, ensure_ascii=False, default=str))  # 16.12: заголовок-Header не роняет чтение почты


if __name__ == '__main__':
    main()
