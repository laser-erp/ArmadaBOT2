"""Документы водителя → Google Диск, ссылка в таблице (Евгений 8.12: «не могу посмотреть документы, которые отправляет
водитель»). Папка «Документы по перевозкам» стала недоступна боту (File not found), закрытие заказов писало в столбец AA
«Нет». Когда доступ вернули — /drive догружает файлы заказов (files/<номер>/) на Диск и ставит ссылку там, где её нет."""
import json
import os


def service_email():
    try:
        import config
        return json.load(open(config.token)).get('client_email', '')
    except Exception:
        return ''


def orders_without_link():
    """→ [(номер заказа, [файлы])] — у кого есть файлы водителя, а ссылки в столбце AA нет («Нет» или пусто)."""
    from gs.gs import _book, find_id
    from gs.sheets import main as sheet_main
    aa = sheet_main(_book()).col_values(27, value_render_option='FORMULA')
    out = []
    for tid in sorted((d for d in os.listdir('files') if d.isdigit()), key=int) if os.path.isdir('files') else []:
        names = [f for f in sorted(os.listdir(f'files/{tid}')) if os.path.isfile(f'files/{tid}/{f}')]
        if not names:
            continue
        try:
            row = find_id(tid)
        except Exception:
            continue
        cur = aa[row - 1] if row - 1 < len(aa) else ''
        if not cur or 'Нет' in cur:
            out.append((tid, names))
    return out


def backfill():
    """→ (загружено ['№21: 2 файл.'], ошибка или ''). Первая же ошибка Диска — остановка (без доступа дальше нет смысла)."""
    from gs.drive import create_folder, upload_file
    from gs.gs import write_document
    done = []
    for tid, names in orders_without_link():
        try:
            folder_id = create_folder(tid)
            for name in names:
                upload_file(f'files/{tid}/{name}', folder_id)
            write_document(tid, f'https://drive.google.com/drive/u/0/folders/{folder_id}')
        except Exception as e:
            return done, f'заказ №{tid}: {str(e)[:200]}'
        done.append(f'№{tid}: {len(names)} файл.')
    return done, ''
