"""Распознавание фото Яндексом (Yandex Vision OCR) — когда своё (Tesseract) прочитало плохо (Евгений 1.12: карточка
«Ратибора» с экрана — потеряны КПП, р/с, БИК; «А почему ему GPT не помог?»). Тот же ключ, что у YandexGPT
(config.py: YANDEX_API_KEY, YANDEX_FOLDER; роль ai.editor у сервисного аккаунта уже есть). Нет ключа/ошибка — ''."""
import base64
import io
import logging

URL = 'https://ocr.api.cloud.yandex.net/ocr/v1/recognizeText'


def recognize(img):
    """img — PIL.Image → текст (строки) или '' (нет ключа, Яндекс не ответил)."""
    from utils.llm_fields import _cfg
    cfg = _cfg()
    if not cfg:
        return ''
    import requests
    buf = io.BytesIO()
    pic = img.convert('L')
    if max(pic.size) > 3000:  # у Яндекса ограничение на размер — крупное фото уменьшаем
        k = 3000 / max(pic.size)
        pic = pic.resize((int(pic.width * k), int(pic.height * k)))
    pic.save(buf, 'JPEG', quality=90)
    body = {'mimeType': 'JPEG', 'languageCodes': ['ru', 'en'], 'model': 'page',
            'content': base64.b64encode(buf.getvalue()).decode()}
    try:
        r = requests.post(URL, json=body, timeout=40, headers={'Authorization': f'Api-Key {cfg[0]}', 'x-folder-id': cfg[1]})
        r.raise_for_status()
        return r.json()['result']['textAnnotation']['fullText']
    except Exception:
        logging.exception('Распознавание Яндекса: фото не прочитали — остаётся своё')
        return ''
