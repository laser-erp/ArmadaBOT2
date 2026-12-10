"""Итог обновления админам (deploy/self_update.sh → say). 2.12 (Евгений: «снова не пишет, что бот обновился» — он в MAX,
а итог уходил только в Telegram): админу, который сейчас пишет в MAX, — в MAX, остальным — в Telegram, как раньше."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import requests  # noqa: E402
import config  # noqa: E402


def to_max(target, text):
    from maxbot import api, outgoing

    async def go():
        try:
            return await api.send(target['max_user'], None, text)
        finally:
            for s in list(api._sessions.values()):
                await s.close()
    return outgoing._mid(asyncio.run(go()))


def main(text, ttl=None):
    from utils import ephemeral  # 7.12: «Что нового» — не навсегда; ошибки (❌) остаются
    ttl = ttl or (ephemeral.NEWS if text.startswith('✅') else None)
    for a in config.admin:
        try:
            from maxbot import api, store
            t = store.target(a) if api.token() else None
            if t:
                mid = to_max(t, text)
                if ttl:
                    ephemeral.add(a, 'max', mid, ttl)
                continue
        except Exception:
            pass  # MAX не ответил — отправим в Telegram
        try:
            r = requests.post(f'https://api.telegram.org/bot{config.bot_api}/sendMessage',
                              data={'chat_id': a, 'text': text, 'disable_web_page_preview': 'true'}, timeout=10)  # 8.12: без превью ссылок
            if ttl:
                ephemeral.add(a, 'tg', (r.json().get('result') or {}).get('message_id'), ttl)
        except Exception:
            pass


if __name__ == '__main__':
    main(sys.argv[1])
