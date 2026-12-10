"""1.12: фото экрана — своё распознавание плохое → текст от Яндекса; нет ключа/ошибка → своё. Без сети.
Запуск: python tests/test_yandex_ocr.py"""
import os
import sys
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.modules.setdefault('config', types.SimpleNamespace(admin=[1]))
from PIL import Image  # noqa: E402
from utils import zayavka_text as zt, llm_fields, yandex_ocr  # noqa: E402

GOOD = 'ИНН\n6685207237\nКПП\n668501001\nБИК\n046577964\nР/с\n40702810038440001081\nК/с\n30101810100000000964'
R = {}


def post(url, json=None, timeout=None, headers=None):
    R['url'] = url
    if R.get('fail'):
        raise OSError('нет сети')
    return types.SimpleNamespace(raise_for_status=lambda: None,
                                 json=lambda: {'result': {'textAnnotation': {'fullText': GOOD}}})


sys.modules['requests'] = types.SimpleNamespace(post=post)
zt._ocr_image = lambda img: 'Карточка предприятия\nКПП'  # своё — без номеров
path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'files', 'test_ocr.jpg')
os.makedirs(os.path.dirname(path), exist_ok=True)
Image.new('RGB', (800, 600), 'white').save(path)
llm_fields._cfg = lambda: ('k', 'f', 'm')
text, how = zt._image(path)
assert how == 'фото (распознал Яндекс)' and '6685207237' in text and R['url'] == yandex_ocr.URL, (how, text)
R['fail'] = True
text, how = zt._image(path)
assert how == 'фото/скриншот' and text.startswith('Карточка'), how  # Яндекс не ответил — своё
llm_fields._cfg = lambda: None
assert yandex_ocr.recognize(Image.new('L', (10, 10))) == ''
# 1.12 «Ратибор» на сервере: своё видит ИНН, к/с, телефон (номеров много), но КПП/БИК/р/с — только подписи
zt._ocr_image = lambda img: ('ИНН 6685207237\nКПП\nОГРН 1226600084303\nБИК\nК/с 30101810100000000964\n'
                              'Телефон +7(343)229-77-90\nРасчетный счет')
assert zt._lost(zt._ocr_image(None)) and not zt._lost(GOOD)
R['fail'] = False
llm_fields._cfg = lambda: ('k', 'f', 'm')
text, how = zt._image(path)
assert how == 'фото (распознал Яндекс)' and '046577964' in text and 'ОГРН' in text, (how, text)
from utils import requisites  # noqa: E402
req = requisites.parse(text, '6685207237')
assert req['kpp'] == '668501001' and req['accountId'] == '40702810038440001081/046577964', req
os.remove(path)
print('OK')
