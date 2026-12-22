"""Клиентский аванс в Армаде (staging /payments/advances): записать предоплату и разнести по заказам.
clientId — id компании-заказчика в Армаде; для нового заказчика — utils.armada_sync.push_client(inn).
Не выкладывать в прод без «ок» Евгения."""
from utils.armada_sync import _call, space_id


def list_advances():
    """Список поступлений-авансов + остаток balanceKop (копейки). None — если space не найден/ошибка."""
    if not space_id():
        return None
    try:
        return _call('GET', '/payments/advances')
    except Exception:
        return None


def post_advance(client_id, amount_kop, date, purpose, client_name='', source='bank'):
    """Записать поступление-предоплату клиента. amount_kop — копейки. Возвращает dict или None."""
    sid = space_id()
    if not sid or not client_id:
        return None
    try:
        return _call('POST', '/payments/advances', {
            'spaceId': sid,
            'clientId': str(client_id),
            'clientName': str(client_name or ''),
            'date': str(date or ''),
            'amountKop': int(amount_kop or 0),
            'purpose': str(purpose or ''),
            'source': str(source or 'bank'),
        })
    except Exception:
        return None


def allocate_advance(advance_id, allocations):
    """Разнести аванс на заказы: [{orderId, orderSeq, amountKop, at}]. Возвращает dict или None."""
    if not advance_id:
        return None
    try:
        return _call('PATCH', f'/payments/advances/{advance_id}/allocations', {'allocations': allocations or []})
    except Exception:
        return None
