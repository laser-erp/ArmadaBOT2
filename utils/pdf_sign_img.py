"""Подпись и печать на фото/скане заявки (по распознанным словам). Раньше — в utils/pdf_sign.py."""
import io


def sign_image(data):
    """Фото/скан заявки → (байты JPEG, '') или (None, причина)."""
    from PIL import Image
    import pytesseract
    from utils.pdf_sign import _imgs, _spots
    sign, stamp = _imgs()
    if not sign and not stamp:
        return None, 'не загружены подпись и печать'
    img = Image.open(io.BytesIO(data)).convert('RGB')
    d = pytesseract.image_to_data(img, lang='rus', output_type=pytesseract.Output.DICT)
    words = [(d['left'][i], d['top'][i], d['left'][i] + d['width'][i], d['top'][i] + d['height'][i], d['text'][i])
             for i in range(len(d['text'])) if d['text'][i].strip()]
    spots = _spots(words, img.height, img.width)
    if not spots:
        return None, 'не нашёл на фото место подписи перевозчика'
    for path, box in ((stamp, spots[1]), (sign, spots[0])):
        if path:
            pic = Image.open(path).convert('RGBA')
            w, h = int(box[2] - box[0]), int(box[3] - box[1])
            pic.thumbnail((w, h))
            img.paste(pic, (int(box[0]), int(box[1])), pic)
    buf = io.BytesIO()
    img.save(buf, 'JPEG', quality=90)
    return buf.getvalue(), ''
