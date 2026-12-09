"""Один раз создаёт пустые шаблоны Office в commands/templates/.

Нужен только разработчику (pip install python-docx openpyxl python-pptx).
Самому Axel эти библиотеки не нужны: он просто копирует готовые шаблоны.
"""
from pathlib import Path

import docx
import openpyxl
from pptx import Presentation
from pptx.util import Emu

out = Path(__file__).resolve().parent.parent / "commands" / "templates"
out.mkdir(parents=True, exist_ok=True)

docx.Document().save(out / "empty.docx")

wb = openpyxl.Workbook()
wb.active.title = "Лист1"
wb.save(out / "empty.xlsx")

prs = Presentation()
prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)  # 16:9
prs.save(out / "empty.pptx")
print("готово:", *sorted(p.name for p in out.iterdir()))
