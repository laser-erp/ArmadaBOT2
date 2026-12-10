"""/gpt — работает ли нейросеть Яндекса (Евгений 1.12: «GPT тоже не подключился»). Один короткий запрос (копейки),
ответ: работает / нет ключа / Яндекс отказал (код). Ключ не показываем."""
import time

from aiogram import Dispatcher
from aiogram.types import Message

import config
from utils.busy import run


def ping():
    import requests
    from utils import llm_fields
    cfg = llm_fields._cfg()
    if not cfg:
        return '❌ YandexGPT: ключа нет в настройках бота (config.py на сервере).'
    t = time.time()
    body = {'modelUri': f'gpt://{cfg[1]}/{cfg[2]}', 'completionOptions': {'stream': False, 'temperature': 0, 'maxTokens': '20'},
            'messages': [{'role': 'user', 'text': 'Ответь одним словом: работаю'}]}
    try:
        r = requests.post(llm_fields.URL, json=body, timeout=30,
                          headers={'Authorization': f'Api-Key {cfg[0]}', 'x-folder-id': cfg[1]})
    except Exception as e:
        return f'❌ YandexGPT не ответил: {type(e).__name__}'
    if r.status_code != 200:
        why = {401: 'ключ не подходит', 403: 'у ключа нет права ai.languageModels.user или не оплачен биллинг'}
        return f'❌ YandexGPT отказал: {r.status_code} — {why.get(r.status_code, r.text[:150])}'
    text = r.json()['result']['alternatives'][0]['message']['text'].strip()
    from PIL import Image, ImageDraw  # 1.12: и распознавание фото Яндексом
    from utils.yandex_ocr import recognize
    pic = Image.new('L', (600, 120), 255)
    ImageDraw.Draw(pic).text((20, 40), 'INN 6685207237', fill=0)
    ocr = '✅ распознавание фото Яндексом работает' if '6685207237' in recognize(pic.resize((1200, 240))).replace(' ', '') \
        else '⚠️ распознавание фото Яндексом не ответило — фото читает свой распознаватель'
    return (f'✅ YandexGPT работает (ответ за {time.time() - t:.1f} с: «{text[:40]}»).\n{ocr}.\n'
            'Где он помогает: дочитывает заявки (пустые пункты, сверка с образцами заказчика) и решает, '
            'есть ли в ответе заказчика данные для водителя. Карточки предприятий бот читает сам, без нейросети.')


async def gpt_cmd(message: Message):
    await message.answer(await run(ping))


def register_gpt_check(dp: Dispatcher):
    dp.register_message_handler(gpt_cmd, lambda m: m.from_user.id in config.admin, commands=['gpt'], state='*')
