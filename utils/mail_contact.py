"""Кто пишет заявку: имя и телефон из подписи письма (Евгений 7.12: «почему я вижу подпись во входящем письме, а бот нет!»).
Бот читал только вложение (PDF/Word); подпись «С уважением, ООО ТЭК «Юнион» … +7 (981) 203-91-01 Екатерина» — в тексте письма,
а текст письма в заявке не сохранялся. Теперь: имя рядом с телефоном → строка «Екатерина, +7 (981) 203-91-01»."""
import re

PHONE = re.compile(r'(?:\+7|8)[\s\-(]*\d{3}[\s\-)]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}')
NOT_NAME = {'с', 'уважением', 'ооо', 'оао', 'ип', 'зао', 'тэк', 'юнион', 'тел', 'телефон', 'моб', 'мобильный', 'почтовый', 'адрес',
            'при', 'оформлении', 'менеджер', 'логист', 'диспетчер', 'директор', 'отдел', 'компания', 'тк', 'бухгалтерия', 'звоните', 'добрый', 'день', 'здравствуйте', 'вечер', 'позвоните', 'спасибо'}
WORD = re.compile(r'[А-ЯЁ][а-яё]{2,20}')


def parse(body):
    """→ (имя, телефон) или ('', ''): первый телефон в тексте; имя — слово сразу после него («… 203-91-01 Екатерина»),
    иначе слова-имя перед ним («Ольга Петровна, тел. 8 911 …»)."""
    text = re.sub(r'\s+', ' ', body or '')
    m = PHONE.search(text)
    if not m:
        return '', ''
    phone = m.group().strip()
    after = WORD.match(text[m.end():].lstrip(' ,;:—-'))
    if after and after.group().lower() not in NOT_NAME:
        return after.group(), phone
    words = re.findall(r'[А-ЯЁа-яё.]+', text[:m.start()])
    name = []
    for w in reversed(words):  # слова перед телефоном: пропускаем «тел.», берём подряд идущие имена
        if not name and w.lower().strip('.') in NOT_NAME:
            continue
        if WORD.fullmatch(w) and w.lower() not in NOT_NAME and len(name) < 3:
            name.insert(0, w)
        else:
            break
    return ' '.join(name), phone


def line(body):
    name, phone = parse(body)
    return ', '.join(x for x in (name, phone) if x)
