"""Google Диск — от имени сервисного аккаунта (config.token — тот же ключ, что у gspread).
30.11: PyDrive ждал файл старого вида (поле '_module') → KeyError, на Диск не грузилось ничего. Теперь — Drive API v3
напрямую; объекты повторяют то, чем пользовался код с PyDrive (CreateFile/Upload/SetContentFile/InsertPermission/ListFile),
чтобы не трогать вызывающие места. Общие диски — supportsAllDrives."""
import mimetypes

import config

_drive_instance = None
SCOPES = ['https://www.googleapis.com/auth/drive']
ALL = {'supportsAllDrives': True}


def _service():
    from google.oauth2.service_account import Credentials
    from googleapiclient.discovery import build
    creds = Credentials.from_service_account_file(config.token, scopes=SCOPES)
    return build('drive', 'v3', credentials=creds, cache_discovery=False)


class _File(dict):
    def __init__(self, svc, meta):
        super().__init__()
        self.svc, self.path = svc, None
        self.meta = {'name': meta.get('title') or meta.get('name', ''),
                     'parents': [p['id'] if isinstance(p, dict) else p for p in meta.get('parents', [])]}
        if meta.get('mimeType'):
            self.meta['mimeType'] = meta['mimeType']

    @property
    def metadata(self):
        return self

    def SetContentFile(self, path):
        self.path = path

    def Upload(self):
        from googleapiclient.http import MediaFileUpload
        media = None
        if self.path:
            media = MediaFileUpload(self.path, mimetype=mimetypes.guess_type(self.path)[0] or
                                    'application/octet-stream', resumable=False)
        made = self.svc.files().create(body=self.meta, media_body=media, fields='id,webViewLink', **ALL).execute()
        self.update(made)
        self['alternateLink'] = made.get('webViewLink') or f"https://drive.google.com/file/d/{made['id']}/view"

    def InsertPermission(self, perm):
        body = {'type': perm.get('type', 'anyone'), 'role': perm.get('role', 'reader')}
        return self.svc.permissions().create(fileId=self['id'], body=body, **ALL).execute()


class _List:
    def __init__(self, svc, q):
        self.svc, self.q = svc, q.replace('title=', 'name=')

    def GetList(self):
        got = self.svc.files().list(q=self.q, fields='files(id,name)', includeItemsFromAllDrives=True,
                                    **ALL).execute()
        return [{'id': f['id'], 'title': f['name']} for f in got.get('files', [])]


class _Drive:
    def __init__(self):
        self.svc = _service()

    def CreateFile(self, meta=None):
        return _File(self.svc, meta or {})

    def ListFile(self, params):
        return _List(self.svc, params.get('q', ''))


def _get_drive():
    global _drive_instance
    if _drive_instance is None:
        _drive_instance = _Drive()
    return _drive_instance


def create_folder(name: str):
    from utils import company
    folder_id = company.get('drive_folder')
    folder = _get_drive().CreateFile({'title': name, 'parents': [{'id': folder_id}],
                                      'mimeType': 'application/vnd.google-apps.folder'})
    folder.Upload()
    folder.InsertPermission({'type': 'anyone', 'value': 'anyone', 'role': 'writer'})
    return folder.metadata['id']


def upload_file(name: str, folder_id: str):
    file = _get_drive().CreateFile({'parents': [{'kind': 'drive#fileLink', 'id': folder_id}], 'title': name})
    file.SetContentFile(f'{name}')
    file.Upload()
    file.InsertPermission({'type': 'anyone', 'value': 'anyone', 'role': 'writer'})
