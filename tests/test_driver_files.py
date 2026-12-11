"""11.12: документы водителя — фото фотографией, файлы файлом; формат чиним (MAX присылает WEBP под .jpg).
Запуск: python tests/test_driver_files.py"""
import asyncio
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image  # noqa: E402
from utils import driver_files  # noqa: E402

tmp = tempfile.mkdtemp()

# 1. WEBP внутри .jpg (как приходит из MAX) → настоящий JPEG на том же пути
webp_path = os.path.join(tmp, 'max123.jpg')
Image.new('RGB', (1440, 1920), (200, 30, 30)).save(webp_path, 'WEBP')
assert Image.open(webp_path).format == 'WEBP'
assert driver_files.to_jpeg(webp_path) is True
assert Image.open(webp_path).format == 'JPEG', Image.open(webp_path).format
assert os.path.getsize(webp_path) > 1000

# 2. photo_bytes отдаёт настоящий JPEG и имя .jpg
raw, name = driver_files.photo_bytes(webp_path)
assert raw and name == 'max123.jpg', (len(raw or b''), name)
assert raw[:2] == b'\xff\xd8', raw[:2]  # маркер JPEG

# 3. не картинка — не трогаем: файл уйдёт как файл
pdf_path = os.path.join(tmp, 'ttn.pdf')
open(pdf_path, 'wb').write(b'%PDF-1.4 test')
assert driver_files.to_jpeg(pdf_path) is False
assert open(pdf_path, 'rb').read() == b'%PDF-1.4 test'
assert driver_files.photo_bytes(pdf_path) == (None, None)


class Bot:
    def __init__(self):
        self.calls = []

    async def send_photo(self, chat_id, photo, caption=''):
        self.calls.append(('photo', chat_id, caption, photo.filename))

    async def send_document(self, chat_id, document, caption=''):
        self.calls.append(('file', chat_id, caption, document.filename))


# 4. в чат: фото — фотографией, pdf — файлом
bot = Bot()
asyncio.run(driver_files.send_to_chat(bot, 1, webp_path, 'Заказ №24: маршрут'))
asyncio.run(driver_files.send_to_chat(bot, 1, pdf_path, 'Заказ №24: маршрут'))
assert [c[0] for c in bot.calls] == ['photo', 'file'], bot.calls
assert bot.calls[0][3].endswith('.jpg') and bot.calls[1][3] == 'ttn.pdf', bot.calls
assert bot.calls[0][2] == 'Заказ №24: маршрут'

print('ok: фото уходит фотографией, pdf — файлом, формат чинится')
