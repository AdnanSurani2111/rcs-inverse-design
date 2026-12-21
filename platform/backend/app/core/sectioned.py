"""Colour-sectioned tables (Candidate ID | Composition | Process | Properties) for CSV and Excel files.

Same colours as the GUI tables: grey = identification, teal = Composition, brown = Process,
violet = Properties.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

HEAD = {"ID": "334155", "A": "1E5F69", "B": "7C513A", "C": "5B497E"}
SUB = {"ID": "E2E8F0", "A": "DDF0F0", "B": "F4E6DB", "C": "EDE7F6"}
BODY = {"ID": ("FFFFFF", "F5F8FB"), "A": ("F2FAFA", "E8F5F5"), "B": ("FBF5F0", "F6ECE4"), "C": ("F8F5FC", "F1ECF8")}
STATUS = {"Passed": ("DCFCE7", "166534"), "Failed": ("FEE2E2", "991B1B")}


def to_csv_frame(cols: list[tuple[str, str]], rows: list[dict], names: dict[str, str]) -> pd.DataFrame:
    """CSV cannot carry colours, so every header is prefixed with its section name."""
    return pd.DataFrame([{(f"{names[s]} | {h}" if s != "ID" else h): r.get(h) for s, h in cols} for r in rows])


def write_xlsx(path: Path, sheets: list[tuple[str, list[tuple[str, str]], list[dict]]], names: dict[str, str],
               heading: str, subtitle: str, formats: dict[str, str] | None = None) -> Path:
    """sheets = [(sheet title, [(section, header)], rows as dicts keyed by header)]."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    formats = formats or {}
    thin = Side(style="thin", color="D8E0EB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    wb = Workbook()
    for k, (title, cols, rows) in enumerate(sheets):
        ws = wb.active if k == 0 else wb.create_sheet()
        ws.title = title[:31]
        ws.sheet_view.showGridLines = False
        last = get_column_letter(len(cols))
        ws.merge_cells(f"A1:{last}1")
        ws["A1"] = f"{heading.upper()}  |  {title.upper()}  |  {len(rows)} ROWS"
        ws["A1"].font = Font(bold=True, size=15, color="FFFFFF")
        ws["A1"].fill = PatternFill("solid", fgColor="263750")
        ws.row_dimensions[1].height = 35
        ws.merge_cells(f"A2:{last}2")
        ws["A2"] = subtitle
        ws["A2"].font = Font(size=10, color="67788D")
        start = 1
        for j in range(1, len(cols) + 1):
            if j == len(cols) or cols[j][0] != cols[j - 1][0]:
                sec = cols[j - 1][0]
                a, b = get_column_letter(start), get_column_letter(j)
                if a != b:
                    ws.merge_cells(f"{a}4:{b}4")
                c = ws[f"{a}4"]
                c.value = names[sec].upper()
                c.font = Font(bold=True, size=11, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor=HEAD[sec])
                c.alignment = Alignment(horizontal="center", vertical="center")
                start = j + 1
        ws.row_dimensions[4].height = 27
        for j, (sec, h) in enumerate(cols, 1):
            c = ws.cell(row=5, column=j, value=h)
            c.fill = PatternFill("solid", fgColor=SUB[sec])
            c.font = Font(bold=True, size=10, color="24364D")
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
            ws.column_dimensions[get_column_letter(j)].width = 22 if sec == "ID" else 18
        ws.row_dimensions[5].height = 62
        for i, r in enumerate(rows):
            n = i + 6
            for j, (sec, h) in enumerate(cols, 1):
                v = r.get(h)
                if isinstance(v, (np.floating, np.integer)):
                    v = v.item()
                if isinstance(v, float) and np.isnan(v):
                    v = None
                c = ws.cell(row=n, column=j, value=v)
                c.fill = PatternFill("solid", fgColor=BODY[sec][i % 2])
                c.border = border
                c.font = Font(size=10, color="24364D")
                if str(v) in STATUS:
                    bg, fg = STATUS[str(v)]
                    c.fill = PatternFill("solid", fgColor=bg)
                    c.font = Font(size=10, bold=True, color=fg)
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    c.alignment = Alignment(horizontal="right")
                    c.number_format = formats.get(h, "0.0000")
                else:
                    c.alignment = Alignment(horizontal="left")
        ws.freeze_panes = "B6"
        ws.auto_filter.ref = f"A5:{last}{len(rows) + 5}"
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
    wb.save(path)
    return path
