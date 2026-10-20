"""
Генератор шаблона Excel для импорта слов.
Запустите: python create_template.py
Создаст файл template_import.xlsx с примерами и описанием колонок.
"""
import sys
sys.path.insert(0, ".")

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter


def create_excel_template():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Словарь"

    # Заголовки
    headers = [
        ("crimean_tatar", "Крымскотатарское слово *"),
        ("russian",       "Русский перевод *"),
        ("part_of_speech","Часть речи"),
        ("transcription", "Транскрипция"),
        ("definition_ru", "Определение (РУ)"),
        ("definition_ct", "Определение (КТ)"),
        ("tags",          "Теги"),
    ]

    # Стили заголовка
    header_fill = PatternFill("solid", fgColor="2B2D42")
    header_font = Font(name="Segoe UI", bold=True, color="FFFFFF", size=11)
    req_fill   = PatternFill("solid", fgColor="4361EE")
    req_font   = Font(name="Segoe UI", bold=True, color="FFFFFF", size=11)
    center     = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin       = Border(
        left=Side(style="thin", color="E0DDD6"),
        right=Side(style="thin", color="E0DDD6"),
        bottom=Side(style="thin", color="E0DDD6"),
    )

    # Row 1 — field names (machine-readable)
    # Row 2 — human labels
    # Row 3+ — data

    # Write header row 1 (field names)
    for col, (field, label) in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=field)
        cell.fill = req_fill if col <= 2 else header_fill
        cell.font = req_font if col <= 2 else header_font
        cell.alignment = center
        cell.border = thin

    # Write header row 2 (labels)
    label_fill = PatternFill("solid", fgColor="EEF0FC")
    label_font = Font(name="Segoe UI", bold=False, color="4361EE", size=10)
    for col, (field, label) in enumerate(headers, 1):
        cell = ws.cell(row=2, column=col, value=label)
        cell.fill = label_fill
        cell.font = label_font
        cell.alignment = center
        cell.border = thin

    # Sample data rows
    samples = [
        ("сув",     "вода",    "существительное", "suv",  "Жидкость без цвета",      "Renksize sıvı",    ""),
        ("атта",    "лошадь",  "существительное", "atta", "",                         "",                 "животные"),
        ("яхшы",    "хорошо",  "наречие",         "yahşı","В хорошей степени",        "",                 ""),
        ("барамын", "я иду",   "глагол",          "",     "",                         "",                 "движение"),
        ("кок",     "синий",   "прилагательное",  "kök",  "",                         "",                 "цвет"),
        ("бир",     "один",    "числительное",    "bir",  "",                         "",                 "числа"),
    ]

    data_font  = Font(name="Segoe UI", size=10)
    even_fill  = PatternFill("solid", fgColor="F8F7F4")
    odd_fill   = PatternFill("solid", fgColor="FFFFFF")

    for i, row_data in enumerate(samples):
        row_num = i + 3
        fill = even_fill if i % 2 == 0 else odd_fill
        for col, value in enumerate(row_data, 1):
            cell = ws.cell(row=row_num, column=col, value=value)
            cell.font = data_font
            cell.fill = fill
            cell.border = thin
            cell.alignment = Alignment(vertical="center")

    # Column widths
    widths = [22, 22, 18, 14, 30, 30, 16]
    for col, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(col)].width = width

    # Row heights
    ws.row_dimensions[1].height = 28
    ws.row_dimensions[2].height = 24
    for i in range(3, 3 + len(samples)):
        ws.row_dimensions[i].height = 20

    # Freeze top 2 rows
    ws.freeze_panes = "A3"

    # Instructions sheet
    ws2 = wb.create_sheet("Инструкция")
    instructions = [
        ("Инструкция по импорту словаря", None),
        ("", None),
        ("Лист 'Словарь' содержит данные для импорта.", None),
        ("Строка 1 — технические названия колонок (не изменяйте!).", None),
        ("Строка 2 — описание колонок (для справки).", None),
        ("Строки 3+ — данные слов.", None),
        ("", None),
        ("Обязательные колонки:", None),
        ("  crimean_tatar — крымскотатарское слово (обязательно)", None),
        ("  russian       — русский перевод (обязательно)", None),
        ("", None),
        ("Необязательные колонки:", None),
        ("  part_of_speech — часть речи", None),
        ("    Допустимые значения: существительное, глагол, прилагательное,", None),
        ("    наречие, местоимение, числительное, предлог, союз, частица,", None),
        ("    междометие, послелог", None),
        ("  transcription — транскрипция (латиница или МФА)", None),
        ("  definition_ru — определение на русском", None),
        ("  definition_ct — определение на крымскотатарском", None),
        ("  tags          — теги через запятую (напр: животные, природа)", None),
        ("", None),
        ("При повторном импорте слова с тем же написанием будут обновлены.", None),
        ("Для очистки строки оставьте ячейку пустой.", None),
    ]
    for row_idx, (text, _) in enumerate(instructions, 1):
        cell = ws2.cell(row=row_idx, column=1, value=text)
        if row_idx == 1:
            cell.font = Font(name="Segoe UI", bold=True, size=14, color="2B2D42")
        elif text.endswith(":"):
            cell.font = Font(name="Segoe UI", bold=True, size=11, color="4361EE")
        else:
            cell.font = Font(name="Segoe UI", size=10, color="374151")

    ws2.column_dimensions["A"].width = 70

    output = "template_import.xlsx"
    wb.save(output)
    print(f"✅ Шаблон создан: {output}")
    print(f"   Откройте в Excel, заполните данные и импортируйте через меню")


if __name__ == "__main__":
    create_excel_template()
