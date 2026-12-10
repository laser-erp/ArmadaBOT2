"""Оформление новой строки заказа — как макрос таблицы «ОТ 2023» (applyDataRowStyle_): оформление C:Z копируется
из строки-образца, высота строки 40. Образец — строка 2 (пустая закреплённая под шапкой; Евгений 24.11: «сделать
не 579, а первую в таком же стиле»), оформлена по строке 579. Поменять стиль новых заказов — поменять строку 2.
Формулы скрипт по-прежнему берёт из 579 — это не трогаем.

Евгений 24.11: «цвета ячеек сами не окрашиваются в единый стиль». Бот вызывал этот макрос по ссылке (GS_macros),
но ссылка с 18.11 отвечает страницей входа Google — строки бота с 16.11 белые. Теперь бот делает то же сам,
одним запросом к таблице. Значения, формулы и условное форматирование (цвет прибыли X) не трогаются.
"""
TEMPLATE_ROW = 2          # образец оформления (24.11); в скрипте «ОТ 2023» оформление пока из 579
FIRST_COL, LAST_COL = 3, 26  # C..Z, как в макросе (24 столбца)
HEIGHT = 40


def _range(sheet_id, first_row, last_row):
    return {'sheetId': sheet_id, 'startRowIndex': first_row - 1, 'endRowIndex': last_row,
            'startColumnIndex': FIRST_COL - 1, 'endColumnIndex': LAST_COL}


def requests(sheet_id, first_row, last_row=None):
    last_row = last_row or first_row
    return [{'copyPaste': {'source': _range(sheet_id, TEMPLATE_ROW, TEMPLATE_ROW),
                           'destination': _range(sheet_id, first_row, last_row), 'pasteType': 'PASTE_FORMAT'}},
            {'updateDimensionProperties': {'range': {'sheetId': sheet_id, 'dimension': 'ROWS',
                                                     'startIndex': first_row - 1, 'endIndex': last_row},
                                           'properties': {'pixelSize': HEIGHT}, 'fields': 'pixelSize'}}]


def apply(ws, first_row, last_row=None):
    ws.spreadsheet.batch_update({'requests': requests(ws.id, first_row, last_row)})
