"""Чтение почты в отдельном процессе с таймаутом (14.12).

Зачем: разбор письма (регулярки по телу/вложениям) выполняется в потоке и держит GIL — одно «плохое»
письмо вешало весь бот на 100% CPU. Теперь чтение и разбор идут в дочернем процессе: завис — убьём,
бот останется жив, а письмо пропустим и скажем админам.
"""
import asyncio
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


async def fetch_new(box, last_uid, folder, timeout=120, imap_folder='INBOX'):
    """→ {'last': int, 'letters': [...]} | {'timeout': True, 'stuck_uid': int|None} | {'error': str}."""
    proc = await asyncio.create_subprocess_exec(
        sys.executable, '-u', os.path.join(ROOT, 'tools', 'mail_fetch.py'),
        box[1], folder, '' if last_uid is None else str(last_uid), imap_folder,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    stuck = {'uid': None}

    async def read_err():
        while True:
            line = await proc.stderr.readline()
            if not line:
                break
            text = line.decode('utf-8', 'replace').strip()
            if text.startswith('UID '):
                try:
                    stuck['uid'] = int(text.split()[1])
                except (IndexError, ValueError):
                    pass

    err_task = asyncio.create_task(read_err())
    try:
        out = await asyncio.wait_for(proc.stdout.read(), timeout=timeout)
        await proc.wait()
    except asyncio.TimeoutError:
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        await proc.wait()
        try:
            await asyncio.wait_for(err_task, 2)
        except Exception:
            err_task.cancel()
        return {'timeout': True, 'stuck_uid': stuck['uid']}
    try:
        await asyncio.wait_for(err_task, 2)
    except Exception:
        err_task.cancel()
    text = (out or b'').decode('utf-8', 'replace').strip()
    if not text:
        return {'error': 'пустой ответ процесса чтения почты'}
    try:
        return json.loads(text)
    except ValueError:
        return {'error': text[-300:]}
