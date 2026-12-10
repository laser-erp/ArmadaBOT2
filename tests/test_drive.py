"""30.11: gs/drive — PyDrive-подобные вызовы поверх Drive API v3 (без сети)."""
import os, sys, types, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from unittest import mock

sys.modules.setdefault('config', types.SimpleNamespace(token='x.json'))


class Exec:
    def __init__(self, v): self.v = v
    def execute(self): return self.v


class Svc:
    def __init__(self): self.calls = []
    def files(self): return self
    def permissions(self): return self
    def create(self, **kw):
        self.calls.append(kw)
        return Exec({'id': 'F1', 'webViewLink': 'L'} if 'media_body' in kw else {})
    def list(self, **kw):
        self.calls.append(kw)
        return Exec({'files': [{'id': 'D1', 'name': 'Заметки'}]})


class DriveTest(unittest.TestCase):
    def test_upload_and_list(self):
        import gs.drive as d
        svc = Svc()
        with mock.patch.object(d, '_service', return_value=svc):
            d._drive_instance = None
            f = d._get_drive().CreateFile({'title': 'a.pdf', 'parents': [{'id': 'P'}]})
            f.Upload()
            self.assertEqual(f['id'], 'F1')
            self.assertEqual(f.get('alternateLink'), 'L')
            self.assertEqual(svc.calls[0]['body'], {'name': 'a.pdf', 'parents': ['P']})
            self.assertTrue(svc.calls[0]['supportsAllDrives'])
            got = d._get_drive().ListFile({'q': "title='Заметки' and trashed=false"}).GetList()
            self.assertEqual(got, [{'id': 'D1', 'title': 'Заметки'}])
            self.assertIn("name='Заметки'", svc.calls[1]['q'])
            d._drive_instance = None


if __name__ == '__main__':
    unittest.main()
