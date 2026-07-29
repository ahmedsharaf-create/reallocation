"""
export_utils.py
----------------
Build a downloadable Excel workbook from the optimization results.
"""

import io
import pandas as pd


def build_excel_bytes(assignment_df: pd.DataFrame, summary_df: pd.DataFrame) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        assignment_df.to_excel(writer, index=False, sheet_name="Assignment Detail")
        summary_df.to_excel(writer, index=False, sheet_name="Manager Summary")
    buffer.seek(0)
    return buffer.getvalue()
