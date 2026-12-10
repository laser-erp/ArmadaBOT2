"""Разово 2.12 (Евгений: «да, праздники делай»): лист «Праздники» и срок оплаты в «Платёжном календаре» с праздниками.
Итог — в журнал обновления."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from gs import holidays_sheet  # noqa: E402

print('Праздники: дописано дат', holidays_sheet.ensure())
print('Календарь: формул срока с праздниками', holidays_sheet.fix_calendar_formulas())
