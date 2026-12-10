"""Лист «Заметки для Claude» (Евгений 26.11: «нашёл много багов, но не знаю как тебе передать, могу только в бот»).
Бот пишет заметку админа строкой: Время · Текст · Файлы · Статус · Ответ Claude. Claude читает лист и отвечает в нём.
Лист создаётся сам последним (порядок листов не трогаем). Скриншоты — в папку Диска «Заметки для Claude»
(без открытого доступа), в строке — ссылки."""
import datetime

from gs.gs import _book
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid

SHEET = 'Заметки для Claude'
HEAD = ['Время (МСК)', 'Заметка', 'Файлы', 'Статус', 'Ответ Claude']
from utils import company  # noqa: E402
PARENT = company.get('drive_folder')  # та же папка Диска, что и документы заказов (gs/drive.py)


def _sheet():
    book = _book()
    try:
        return sheet_ws(book, SHEET)
    except Exception:
        ws = book.add_worksheet(SHEET, rows=500, cols=len(HEAD))
        sheet_created(SHEET, ws)
        ws.update('A1', [HEAD])
        return ws


def _folder():
    from gs.drive import _get_drive
    drive = _get_drive()
    q = f"title='{SHEET}' and '{PARENT}' in parents and mimeType='application/vnd.google-apps.folder' and trashed=false"
    found = drive.ListFile({'q': q}).GetList()
    if found:
        return found[0]['id']
    folder = drive.CreateFile({'title': SHEET, 'parents': [{'id': PARENT}],
                               'mimeType': 'application/vnd.google-apps.folder'})
    folder.Upload()
    return folder['id']


def upload(path):
    """Файл → папка «Заметки для Claude» на Диске (доступ — как у родительской папки) → ссылка."""
    from gs.drive import _get_drive
    f = _get_drive().CreateFile({'title': path.rsplit('/', 1)[-1], 'parents': [{'id': _folder()}]})
    f.SetContentFile(path)
    f.Upload()
    return f.get('alternateLink') or f"https://drive.google.com/file/d/{f['id']}/view"


def add(text, links):
    ws = _sheet()
    row = len(ws.col_values(1)) + 1
    now = (datetime.datetime.utcnow() + datetime.timedelta(hours=3)).strftime('%d.%m.%Y %H:%M')
    ws.update(f'A{row}', [[now, text, '\n'.join(links), 'новая', '']])
    return row
