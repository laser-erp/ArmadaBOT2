"""Разово 26.11: чтение HEIC (фото с iPhone, отправленные файлом) → pillow-heif в venv бота. Без него HEIC уходит как есть."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
r = subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'pillow-heif'], capture_output=True, text=True, timeout=300)
print('pillow-heif:', 'установлен' if r.returncode == 0 else r.stderr[-300:])
sys.path.insert(0, ROOT); os.chdir(ROOT)
try:
    import importlib
    import site
    importlib.reload(site)
    from utils import pack_store
    for x in pack_store.items():  # уже загруженные HEIC (ВУ 26.11) → JPEG
        if x['path'].lower().endswith(('.heic', '.heif')):
            print('HEIC → JPEG:', pack_store.shrink(x['path']))
except Exception as e:
    print('пакет: не переделал HEIC', e)
