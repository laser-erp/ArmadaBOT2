"""Замер входа в почту по шагам (1.12: сервер почты ночью и утром не отвечал — ищем, где и когда).
Строка на каждый вход: время МСК; ящик; шаг: секунды (ok/ошибка); итог. Файл files/mail_probe.csv (не в git),
не больше ~5000 строк (≈ 2 недели). Посмотреть: tail files/mail_probe.csv или «свод» — utils.mail_probe.summary()."""
import contextlib
import datetime
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = os.path.join(ROOT, 'files', 'mail_probe.csv')
KEEP = 5000


class Probe:
    def __init__(self, host, user):
        self.user, self.parts, self.error = user, [], ''

    @contextlib.contextmanager
    def step(self, name):
        t = time.monotonic()
        try:
            yield
        except Exception as e:
            self.parts.append(f'{name}:{time.monotonic() - t:.1f}s:{type(e).__name__}')
            self.error = self.error or f'{name}:{type(e).__name__}'
            raise
        self.parts.append(f'{name}:{time.monotonic() - t:.1f}s')

    def save(self):
        try:
            now = (datetime.datetime.utcnow() + datetime.timedelta(hours=3)).strftime('%d.%m.%Y %H:%M:%S')
            os.makedirs(os.path.dirname(FILE), exist_ok=True)
            with open(FILE, 'a', encoding='utf-8') as f:
                f.write(f'{now};{self.user};{" ".join(self.parts)};{self.error or "ok"}\n')
            with open(FILE, encoding='utf-8') as f:
                lines = f.readlines()
            if len(lines) > KEEP * 1.2:
                with open(FILE, 'w', encoding='utf-8') as f:
                    f.writelines(lines[-KEEP:])
        except Exception:
            pass  # замер не должен мешать почте


def summary(hours=24):
    """Свод за последние часы: сколько входов, сколько сбоев, на каком шаге, когда, самый долгий шаг."""
    try:
        lines = open(FILE, encoding='utf-8').read().splitlines()
    except OSError:
        return 'Замеров ещё нет.'
    since = datetime.datetime.utcnow() + datetime.timedelta(hours=3) - datetime.timedelta(hours=hours)
    rows = []
    for line in lines:
        try:
            when, user, parts, result = line.split(';', 3)
            if datetime.datetime.strptime(when, '%d.%m.%Y %H:%M:%S') >= since:
                rows.append((when, user, parts, result))
        except ValueError:
            continue
    bad = [r for r in rows if r[3] != 'ok']
    slow = max(rows, key=lambda r: max((float(p.split(':')[1][:-1]) for p in r[2].split() if p.count(':') >= 1), default=0),
               default=None)
    out = [f'Входов: {len(rows)}, сбоев: {len(bad)}']
    out += [f'  {w} {u}: {res} ({p})' for w, u, p, res in bad[-15:]]
    if slow:
        out.append(f'Самый долгий: {slow[0]} {slow[1]} — {slow[2]}')
    return '\n'.join(out)
