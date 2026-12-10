"""Разово 30.11: У804РР198 — легковая (Евгений: «в счёте этого писать не нужно») → тип кузова «Легковая»."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bot_settings  # noqa: E402

bodies = {**bot_settings.load().get('bodies', {}), 'У804РР198': 'Легковая'}
bot_settings.save(bodies=bodies)
print('кузов:', bodies)
