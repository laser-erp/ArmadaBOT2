"""Куда ставить подпись и печать, когда правила (utils/pdf_sign) не сработали или встали на текст.
9.12 (Евгений: «зачем под каждую заявку тренируем бота — пусть Яндекс GPT решает»). Порядок:
1) valid — результат правил проверяем: печать/подпись не должны закрывать слова текста;
2) free_spots — ищем ближайшее к нашему блоку («Перевозчик», «ООО АРМАДА») пустое место нужного размера (без нейросети);
3) ask_llm — пустого места нет или нет нашего блока: Яндекс GPT получает строки страницы с координатами и называет место;
   его ответ тоже проверяется (valid) — доверия нет, пока место не прошло проверку."""
import json
import logging
import re

ALLOWED = re.compile(r'(?i)^(_+|м\.?\s?п\.?|подпись|/|\\|[-–—.:,]+|/?подпись/?)$')  # под печатью это нормально
MAX_WORDS = 3  # столько «настоящих» слов печать может задеть (ФИО под чертой и т. п.)
SIZES = (10.0, 8.5, 7.0, 6.0)  # высота строки k: подпись+печать занимают 15,6k × 9,2k


def _combo(x, y, k):
    """Верхний левый угол (x, y) → (подпись, печать) той же формы, что у pdf_sign._on_line."""
    from utils.pdf_sign import _on_line
    return _on_line(x + 7 * k, y + 4.1 * k, k)


def _items(page):
    """(слова [(rect, текст)], картинки [rect], вертикальные/горизонтальные линии [rect])."""
    import pymupdf as fitz
    area = page.rect.width * page.rect.height
    words = [(fitz.Rect(w[:4]), w[4]) for w in page.get_text('words')]
    pics = []
    try:
        pics = [fitz.Rect(i['bbox']) for i in page.get_image_info() if fitz.Rect(i['bbox']).get_area() < area * 0.5]
    except Exception:
        pass
    return words, pics


MARK = re.compile(r'(?i)^(м\.?\s?п\.?|подпись)$')  # наши метки: их печать/подпись как раз накрывают


def valid(page, sign, stamp):
    """Подпись и печать — в пределах листа, не на картинках, и слов текста под ними не больше MAX_WORDS.
    11.12 (заявка Мирончука): если встали на «М.П.»/«Подпись» — рядом мелкий текст бланка, его закрыть можно."""
    import pymupdf as fitz
    pr = page.rect
    words, pics = _items(page)
    boxes = [fitz.Rect(*b) for b in (sign, stamp)]
    if any(b.x0 < 3 or b.y0 < 3 or b.x1 > pr.width - 3 or b.y1 > pr.height - 3 for b in boxes):
        return False
    if any(p.intersects(b) for p in pics for b in boxes):
        return False
    under = [(w, t) for w, t in words if any(w.intersects(b) for b in boxes)]
    hit = [t for w, t in under if not ALLOWED.match(t.strip())]
    anchored = any(MARK.match(t.strip()) for _, t in under)  # 11.12: стоим на метке — текст бланка рядом не помеха
    return len(hit) <= (8 if anchored else MAX_WORDS)


def _anchor(page):
    """Наш блок: нижнее «Перевозчик/Исполнитель/Подрядчик» или «АРМАДА». → (x, y) или None."""
    from utils.pdf_sign import OURS
    ws = [w for w in page.get_text('words') if w[1] > page.rect.height * 0.4]
    ours = [w for w in ws if re.match(OURS, w[4].strip().lower())] or [w for w in ws if 'арм' in w[4].lower() and 'ада' in w[4].lower()]
    if not ours:
        return None
    a = max(ours, key=lambda w: (w[1], w[0]))
    return a[0], a[3]


def free_spots(page):
    """Ближайшее к нашему блоку место без текста и картинок. → (подпись, печать) или None."""
    import pymupdf as fitz
    a = _anchor(page)
    if not a:
        return None
    words, pics = _items(page)
    pad = [(w.x0 - 1.5, w.y0 - 1.5, w.x1 + 1.5, w.y1 + 1.5) for w, t in words if not ALLOWED.match(t.strip())]
    pad += [tuple(p) for p in pics]
    pr = page.rect
    for k in SIZES:
        w, h = 15.6 * k, 9.2 * k
        best = None
        y = max(pr.height * 0.40, 10)
        while y + h <= pr.height - 4:
            band = [p for p in pad if p[3] > y and p[1] < y + h]
            x = 10.0
            while x + w <= pr.width - 10:
                if not any(p[0] < x + w and p[2] > x for p in band):
                    d = ((x + w / 2 - a[0]) ** 2 + (y + h / 2 - a[1]) ** 2) ** 0.5
                    if best is None or d < best[0]:
                        best = (d, x, y)
                x += 6
            y += 6
        if best:
            return _combo(best[1], best[2], k)
    return None


def _lines(page):
    out = []
    for b in page.get_text('blocks'):
        t = re.sub(r'\d{6,}', '…', ' '.join(str(b[4]).split()))[:60]  # длинные номера (паспорт, счета) — не отправляем
        if t:
            out.append(f'[{round(b[0])},{round(b[1])},{round(b[2])},{round(b[3])}] {t}')
    return out[:150]


def ask_llm(page):
    """Яндекс GPT: «где на странице пусто возле нашего блока». → (подпись, печать) или None (нет ключа, нет ответа, не прошло проверку)."""
    from utils.llm_fields import URL, _cfg
    cfg = _cfg()
    if not cfg:
        return None
    import requests
    key, folder, model = cfg
    k = 8.0
    w, h = 15.6 * k, 9.2 * k
    system = (f'Страница {round(page.rect.width)}×{round(page.rect.height)} пунктов. Ниже блоки текста: [x0,y0,x1,y1] текст. '
              'Это заявка заказчика; внизу блок исполнителя «Перевозчик»/«Исполнитель» (ООО «Армада»). Нужно поставить печать и подпись '
              f'исполнителя: найди пустое место размером {round(w)}×{round(h)} рядом с блоком исполнителя (под реквизитами или у «М.П.»/«Подпись»), '
              'не на тексте. Верни только JSON {"x": левый край, "y": верхний край}.')
    body = {'modelUri': f'gpt://{folder}/{model}', 'completionOptions': {'stream': False, 'temperature': 0, 'maxTokens': '100'},
            'messages': [{'role': 'system', 'text': system}, {'role': 'user', 'text': '\n'.join(_lines(page))}]}
    try:
        r = requests.post(URL, json=body, timeout=40, headers={'Authorization': f'Api-Key {key}', 'x-folder-id': folder})
        r.raise_for_status()
        ans = r.json()['result']['alternatives'][0]['message']['text']
        m = re.search(r'\{.*?\}', ans, re.S)
        d = json.loads(m.group()) if m else {}
        sign, stamp = _combo(float(d['x']), float(d['y']), k)
    except Exception:
        logging.exception('Подпись: Яндекс GPT не назвал место')
        return None
    return (sign, stamp) if valid(page, sign, stamp) else None


def choose(page, spots):
    """spots — результат правил (или None) → итоговые (подпись, печать) или None. Логируем, какой путь сработал."""
    if spots and valid(page, *spots):
        return spots
    if not _anchor(page):  # нашего блока на странице нет — не гадаем (и не тратим вызов нейросети)
        return spots
    for name, fn in (('пустое место', free_spots), ('Яндекс GPT', ask_llm)):
        got = fn(page)
        if got and (name != 'пустое место' or valid(page, *got)):
            logging.info('Подпись: место найдено — %s (правила %s)', name, 'не подошли' if spots else 'не нашли')
            return got
    return None
