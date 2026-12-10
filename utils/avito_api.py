"""Официальный API Авито — ТОЛЬКО ЧТЕНИЕ: свой аккаунт, объявления, кошелёк, статистика v2 по неделям
(показы, просмотры, контакты, избранное, расходы — как «Статистика» в Авито Pro) (9.12).
Ключи: AVITO_CLIENT_ID / AVITO_CLIENT_SECRET в config.py на сервере (или в переменных окружения). Ключи и токен
в журнал не пишем. Перенос avito-analytics/api/avito-api.mjs (репо armada-perevozki)."""
import datetime
import os
import re
import time

import requests

BASE = 'https://api.avito.ru'


class AvitoError(Exception):
    pass


def _hide(text):
    return re.sub(r'(access_token|client_secret|token)("?\s*[:=]\s*"?)[^"&\s,}]+', r'\1\2[скрыто]', str(text))[:300]


def keys():
    try:
        import config
        cid, sec = getattr(config, 'AVITO_CLIENT_ID', None), getattr(config, 'AVITO_CLIENT_SECRET', None)
    except Exception:
        cid = sec = None
    return cid or os.environ.get('AVITO_CLIENT_ID'), sec or os.environ.get('AVITO_CLIENT_SECRET')


class Api:
    def __init__(self, client_id, client_secret, gap=1.1):
        if not client_id or not client_secret:
            raise AvitoError('Нет ключей API Авито (AVITO_CLIENT_ID / AVITO_CLIENT_SECRET в config.py).')
        self.cid, self.sec, self.gap, self.tok, self.last = client_id, client_secret, gap, None, 0.0

    def _pace(self):
        wait = self.last + self.gap - time.time()
        if wait > 0:
            time.sleep(wait)
        self.last = time.time()

    def _token(self):
        if self.tok:
            return self.tok
        self._pace()
        r = requests.post(f'{BASE}/token', data={'grant_type': 'client_credentials', 'client_id': self.cid,
                                                 'client_secret': self.sec}, timeout=30)
        j = r.json() if r.headers.get('content-type', '').startswith('application/json') else {}
        if not j.get('access_token'):
            raise AvitoError(f'Авито не выдал токен ({r.status_code} {_hide(j.get("error") or "")}). Проверьте ключи.')
        self.tok = j['access_token']
        return self.tok

    def call(self, method, path, body=None, attempt=0):
        self._pace()
        r = requests.request(method, BASE + path, json=body, timeout=30,
                             headers={'Authorization': 'Bearer ' + self._token(), 'Accept': 'application/json'})
        if r.status_code == 401 and attempt == 0:
            self.tok = None
            return self.call(method, path, body, 1)
        if (r.status_code == 429 or r.status_code >= 500) and attempt < 2:
            time.sleep(3 * (attempt + 1))
            return self.call(method, path, body, attempt + 1)
        if not r.ok:
            raise AvitoError(f'{method} {path}: {r.status_code} {_hide(r.text)}')
        return r.json()

    def self_id(self):
        return self.call('GET', '/core/v1/accounts/self')['id']

    def items(self, status='active'):
        out = []
        for page in range(1, 21):
            lst = self.call('GET', f'/core/v1/items?per_page=100&page={page}&status={status}').get('resources') or []
            out += lst
            if len(lst) < 100:
                break
        return out

    def weeks(self, user_id, date_from, date_to):
        """Статистика v2 по неделям (как «Статистика» в Авито Pro): {пн: {impressions, views, contacts, favorites,
        spend, promo, presence}}; расходы — в рублях (API отдаёт копейки)."""
        r = self.call('POST', f'/stats/v2/accounts/{user_id}/items', {
            'dateFrom': date_from, 'dateTo': date_to, 'grouping': 'week', 'limit': 100, 'offset': 0,
            'metrics': ['impressions', 'views', 'contacts', 'favorites', 'allSpending', 'promoSpending',
                        'presenceSpending']})
        out = {}
        for g in (r.get('result') or {}).get('groupings') or []:
            m = {x['slug']: x.get('value') or 0 for x in g.get('metrics') or []}
            mon = datetime.datetime.fromtimestamp(g['id'], datetime.timezone.utc).date()
            out[mon] = {'impressions': m.get('impressions', 0), 'views': m.get('views', 0),
                        'contacts': m.get('contacts', 0), 'favorites': m.get('favorites', 0),
                        'spend': round(m.get('allSpending', 0) / 100), 'promo': round(m.get('promoSpending', 0) / 100),
                        'presence': round(m.get('presenceSpending', 0) / 100)}
        return out

    def wallet(self, user_id):
        """Кошелёк Авито, ₽ (реальные деньги, без бонусов)."""
        return float(self.call('GET', f'/core/v1/accounts/{user_id}/balance/').get('real') or 0)


def fetch(date_from, date_to):
    """→ (число активных объявлений, недели {пн: метрики}, кошелёк ₽). Сеть; вызывать через utils.busy.run."""
    api = Api(*keys())
    uid = api.self_id()
    return len(api.items()), api.weeks(uid, date_from, date_to), api.wallet(uid)
