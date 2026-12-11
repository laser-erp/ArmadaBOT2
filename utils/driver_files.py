"""Как бот показывает документы водителя (11.12: Евгений — «а почему они как файлы, а не как фото?»).
MAX присылает фото в WEBP, а бот сохранял его как .jpg: при скачивании система не понимала формат и
предупреждала «Это файл для установки». Теперь: картинки пересохраняем в настоящий JPEG, а в чат
отправляем фотографией (видно сразу), файлы (PDF и прочее) — файлом с настоящим именем."""
import io
import os


def to_jpeg(path, max_side=2000):
    """Приводит картинку в файле к настоящему JPEG на месте. Не картинка — False (файл не трогаем)."""
    try:
        from PIL import Image, ImageOps
        im = Image.open(path)
        im = ImageOps.exif_transpose(im)  # фото с телефона: не заваливать набок
        if max(im.size) > max_side:
            im.thumbnail((max_side, max_side))
        tmp = f'{path}.tmp'
        im.convert('RGB').save(tmp, 'JPEG', quality=90)
        os.replace(tmp, path)
        return True
    except Exception:
        try:
            os.remove(f'{path}.tmp')
        except OSError:
            pass
        return False


def photo_bytes(path):
    """(bytes JPEG, имя.jpg) для отправки фотографией; (None, None) — если это не картинка."""
    try:
        from PIL import Image, ImageOps
        im = ImageOps.exif_transpose(Image.open(path))
        if max(im.size) > 2000:
            im.thumbnail((2000, 2000))
        buf = io.BytesIO()
        im.convert('RGB').save(buf, 'JPEG', quality=90)
        return buf.getvalue(), os.path.splitext(os.path.basename(path))[0] + '.jpg'
    except Exception:
        return None, None


async def send_to_chat(bot, chat_id, path, caption=''):
    """Фото — фотографией (без «Скачать» и предупреждений), остальное — файлом с именем."""
    from aiogram.types import InputFile
    raw, name = photo_bytes(path)
    if raw:
        await bot.send_photo(chat_id, InputFile(io.BytesIO(raw), filename=name), caption=caption)
    else:
        await bot.send_document(chat_id, InputFile(path, filename=os.path.basename(path)), caption=caption)
