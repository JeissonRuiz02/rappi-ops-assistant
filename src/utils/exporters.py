import csv
import io
import re
from typing import List, Dict
import textwrap

from fpdf import FPDF


def records_to_csv_bytes(records: List[Dict]) -> bytes:
    if not records:
        return b""
    headers = list(records[0].keys())
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=headers)
    writer.writeheader()
    writer.writerows(records)
    return output.getvalue().encode("utf-8")


def markdown_to_plain_text(markdown_text: str) -> str:
    text = markdown_text
    text = re.sub(r"```[\s\S]*?```", "", text)
    text = re.sub(r"^#+\s*", "", text, flags=re.MULTILINE)
    text = text.replace("**", "")
    text = text.replace("`", "")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def text_to_pdf_bytes(title: str, body_text: str) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Arial", "B", 14)
    pdf.multi_cell(0, 8, title)
    pdf.ln(2)
    pdf.set_font("Arial", size=10)
    max_chars_per_line = 110

    for raw_line in body_text.splitlines():
        # Normalize tabs and force hard-wrap to avoid FPDF line-break edge cases.
        normalized = raw_line.replace("\t", "    ")
        wrapped_chunks = textwrap.wrap(
            normalized,
            width=max_chars_per_line,
            break_long_words=True,
            break_on_hyphens=False,
            drop_whitespace=False,
        )
        if not wrapped_chunks:
            wrapped_chunks = [""]

        for chunk in wrapped_chunks:
            safe_line = chunk.encode("latin-1", errors="ignore").decode("latin-1")
            pdf.set_x(pdf.l_margin)
            # Use explicit width to avoid auto-width glitches at right margin.
            pdf.multi_cell(pdf.epw, 6, safe_line)
    out = pdf.output(dest="S")
    if isinstance(out, str):
        return out.encode("latin-1")
    return bytes(out)
