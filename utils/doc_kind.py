"""Что за документ (Евгений 30.11: «он должен понимать, какие документы я ему присылаю» и «какие мне присылают»).
По тексту (распознанному с фото/PDF/Word) и полям заявки → вид документа и короткое название для сообщения.
Порядок важен: сначала узкие признаки (СТС, ВУ, чек почты), потом общие (договор, счёт)."""
import re

from utils import company  # noqa: E402
OUR_INN = company.get('inn')

KINDS = {  # вид: (название для сообщения, признаки — любой из)
    'sts': ('СТС (свидетельство о регистрации ТС)', r'свидетельство\s+о\s+регистрации\s+т|certificat\s+d.immatriculation'),
    'vu': ('водительское удостоверение', r'водительское\s+удостоверени|driving\s+licen[cs]e|permis\s+de\s+conduire'),
    'lease': ('договор аренды ТС', r'договор\w*\s+аренды\s+(?:транспортн|автомоб|т\.?\s*с)'),
    'ttn': ('транспортная накладная', r'транспортн\w+\s+накладн|\bэтрн\b|товарно-транспортн'),
    'upd': ('УПД', r'универсальн\w+\s+передаточн|\bупд\b'),
    'act': ('акт выполненных работ / оказанных услуг', r'\bакт\b[^\n]{0,40}(?:выполненн|оказанн|сдачи|приёмк|приемк)|\bакт\s*№'),
    'payment': ('платёжное поручение', r'платёжное\s+поручени|платежное\s+поручени'),
    'bill': ('счёт на оплату', r'сч[её]т\s+на\s+оплату|сч[её]т\s*№\s*\d+\s+от'),
    'claim': ('претензия', r'\bпретензи'),
    'contract': ('договор', r'\bдоговор\b(?!-?\s*заявк)'),
}


def kind(text, fields=None):
    """→ (вид, название). Вид: zayavka, receipt_post, own_card, card, sts, vu, lease, ttn, upd, act, payment,
    bill, claim, contract, unknown."""
    t = (text or '').lower()
    fields = fields or {}
    for k in ('sts', 'vu', 'lease'):  # документы машины/водителя — раньше заявки (в них бывают адреса и даты)
        if re.search(KINDS[k][1], t):
            return k, KINDS[k][0]
    if fields.get('load') and fields.get('unload'):  # 30.11: заявка с адресами — раньше чека (в ней бывает «почт…»)
        return 'zayavka', 'заявка на перевозку'
    from utils.post_receipt import is_receipt
    if is_receipt(text):
        return 'receipt_post', 'чек Почты России'
    from utils.shop_receipt import is_shop_receipt
    if is_shop_receipt(text):  # 2.12: чек магазина — не карточка (в нём ИНН и «ПАО СБЕРБАНК»)
        return 'receipt_shop', 'кассовый чек магазина'
    if fields.get('load') or fields.get('unload'):
        return 'zayavka', 'заявка на перевозку'
    card_like = re.search(r'расч[её]тн\w*\s+сч[её]т|корреспондентск|\bбик\b|\bр/с\b', t) and re.search(r'\bинн\b', t)
    if card_like and not re.search(r'адрес\w*\s+(?:погрузки|загрузки|разгрузки|выгрузки)', t):
        # 30.11: карточка Мирончука (реквизиты + «как оформлять документы», в тексте «Договор-Заявка №») — не заявка
        if OUR_INN in t and not re.search(r'заказчик|покупател|плательщик', t):
            return 'own_card', f'карточка нашей организации ({company.get("name")})'
        return 'card', 'карточка организации (реквизиты)'
    if re.search(r'заявк\w*\s+на\s+(?:перевозк|разовую)|договор-?\s*заявк', t):
        return 'zayavka', 'заявка на перевозку'  # и заявка, где поля не распознались, — админ поправит кнопками
    for k in ('ttn', 'upd', 'act', 'payment', 'bill', 'claim'):
        if re.search(KINDS[k][1], t):
            return k, KINDS[k][0]
    if re.search(r'карточк\w*\s+(?:предприяти|организаци|компани|контрагент)|реквизит', t) and \
            re.search(r'\bинн\b', t):
        if OUR_INN in t and not re.search(r'заказчик|покупател|плательщик', t):
            return 'own_card', f'карточка нашей организации ({company.get("name")})'
        return 'card', 'карточка организации (реквизиты)'
    if re.search(KINDS['contract'][1], t):
        return 'contract', KINDS['contract'][0]
    return 'unknown', 'не понял, что это'


PACK = {'sts': 'СТС', 'vu': 'Водительское удостоверение', 'lease': 'Договор аренды ТС',
        'own_card': 'Карточка организации'}  # вид → раздел пакета «Данные перевозчика»
