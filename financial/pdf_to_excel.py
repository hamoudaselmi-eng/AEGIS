"""
PDF-to-Excel converter for the Carthage Risk-Financing case.

Main features
-------------
- Reads native-text and mixed PDF pages.
- Tries bordered-table and borderless-table extraction.
- Uses coordinate clustering as a fallback.
- Optionally uses Tesseract OCR for scanned pages when installed.
- Scores and removes duplicate table candidates.
- Cleans headers and exports a formatted Excel workbook.
- Supports one PDF or a complete folder of PDFs.

Examples
--------
    python pdf_to_excel.py input.pdf
    python pdf_to_excel.py input.pdf -o converted_excel/input.xlsx
    python financial/pdf_to_excel.py data/financial_documents --output-dir data/converted_excel
    python pdf_to_excel.py scanned.pdf --ocr
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import re
import statistics
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Sequence

import fitz  # PyMuPDF
import pdfplumber
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

LOGGER = logging.getLogger("pdf_to_excel")

try:
    import pytesseract
    from PIL import Image

    OCR_IMPORT_AVAILABLE = True
except ImportError:
    OCR_IMPORT_AVAILABLE = False


LINE_SETTINGS = {
    "vertical_strategy": "lines",
    "horizontal_strategy": "lines",
    "snap_tolerance": 5,
    "join_tolerance": 5,
    "edge_min_length": 12,
    "intersection_x_tolerance": 5,
    "intersection_y_tolerance": 5,
    "text_x_tolerance": 4,
    "text_y_tolerance": 4,
}

TEXT_SETTINGS = {
    "vertical_strategy": "text",
    "horizontal_strategy": "text",
    "snap_tolerance": 5,
    "text_x_tolerance": 4,
    "text_y_tolerance": 4,
    "min_words_vertical": 4,
    "min_words_horizontal": 2,
}

INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
NUMBER_PATTERN = re.compile(
    r"^\(?[-+]?\s*(?:[A-Z]{3}|TND|DT|USD|EUR|%|€|\$)?\s*"
    r"(?:\d{1,3}(?:[ ,.']\d{3})*|\d+)(?:[.,]\d+)?\s*%?\)?$",
    flags=re.IGNORECASE,
)


@dataclass
class Candidate:
    page_number: int
    strategy: str
    rows: list[list[str]]
    score: float = 0.0


@dataclass
class ExportedTable:
    sheet_name: str
    page_number: int
    strategy: str
    score: float
    rows: int
    columns: int


@dataclass
class ConversionResult:
    source_pdf: str
    output_excel: str
    page_count: int
    page_types: dict[str, int]
    tables: list[ExportedTable]
    warnings: list[str]


def normalize_cell(value: object) -> str:
    """Normalize a PDF cell without changing its meaning."""
    if value is None:
        return ""
    text = str(value).replace("\x00", " ").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def is_number_like(value: str) -> bool:
    text = normalize_cell(value)
    if not text or len(text) > 50:
        return False
    return bool(NUMBER_PATTERN.match(text))


def rectangularize(rows: Sequence[Sequence[object]]) -> list[list[str]]:
    cleaned = [[normalize_cell(cell) for cell in row] for row in rows]
    if not cleaned:
        return []
    width = max((len(row) for row in cleaned), default=0)
    return [row + [""] * (width - len(row)) for row in cleaned]


def drop_empty_edges(rows: list[list[str]]) -> list[list[str]]:
    if not rows:
        return []

    rows = [row for row in rows if any(normalize_cell(cell) for cell in row)]
    if not rows:
        return []

    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]
    keep_columns = [
        index for index in range(width)
        if any(normalize_cell(row[index]) for row in rows)
    ]
    if not keep_columns:
        return []
    return [[row[index] for index in keep_columns] for row in rows]


def make_unique_headers(values: Sequence[str]) -> list[str]:
    headers: list[str] = []
    used: dict[str, int] = {}
    for index, value in enumerate(values, start=1):
        base = normalize_cell(value).replace("\n", " ") or f"Column_{index}"
        base = base[:100]
        count = used.get(base.casefold(), 0) + 1
        used[base.casefold()] = count
        headers.append(base if count == 1 else f"{base}_{count}")
    return headers


def header_quality(row: Sequence[str]) -> float:
    nonempty = [normalize_cell(cell) for cell in row if normalize_cell(cell)]
    if len(nonempty) < 2:
        return -1.0
    text_cells = sum(not is_number_like(cell) for cell in nonempty)
    unique_ratio = len({cell.casefold() for cell in nonempty}) / len(nonempty)
    short_ratio = sum(len(cell) <= 80 for cell in nonempty) / len(nonempty)
    return 0.50 * (text_cells / len(nonempty)) + 0.30 * unique_ratio + 0.20 * short_ratio


def clean_table(rows: Sequence[Sequence[object]]) -> list[list[str]]:
    """Clean a candidate and promote a likely header row."""
    table = drop_empty_edges(rectangularize(rows))
    if len(table) < 2 or len(table[0]) < 2:
        return []

    # Look for the most plausible header near the top. This removes report
    # titles that sometimes appear above the actual table.
    search_limit = min(6, len(table) - 1)
    qualities = [header_quality(table[index]) for index in range(search_limit)]
    header_index = max(range(search_limit), key=lambda idx: qualities[idx])
    if qualities[header_index] < 0.25:
        header_index = 0

    header = make_unique_headers(table[header_index])
    body = table[header_index + 1 :]

    # Remove rows that repeat the header on multi-page reports.
    header_norm = [cell.casefold() for cell in header]
    cleaned_body: list[list[str]] = []
    for row in body:
        padded = row + [""] * (len(header) - len(row))
        padded = padded[: len(header)]
        row_norm = [normalize_cell(cell).replace("\n", " ").casefold() for cell in padded]
        similarity = sum(a == b and a != "" for a, b in zip(header_norm, row_norm)) / max(len(header), 1)
        if similarity >= 0.70:
            continue
        if any(padded):
            cleaned_body.append(padded)

    if not cleaned_body:
        return []
    return [header] + cleaned_body


def score_table(rows: Sequence[Sequence[str]]) -> float:
    if len(rows) < 2:
        return 0.0
    width = max((len(row) for row in rows), default=0)
    if width < 2:
        return 0.0

    cells = [normalize_cell(cell) for row in rows for cell in row]
    filled = [cell for cell in cells if cell]
    if not filled:
        return 0.0

    fill_ratio = len(filled) / max(len(cells), 1)
    row_consistency = sum(len(row) == width for row in rows) / len(rows)
    numeric_ratio = sum(is_number_like(cell) for cell in filled) / len(filled)
    header_score = max(0.0, header_quality(rows[0]))
    size_score = min(1.0, math.log2(max(len(rows), 2)) / 5) * min(1.0, width / 6)

    score = (
        0.25 * fill_ratio
        + 0.20 * row_consistency
        + 0.20 * min(1.0, numeric_ratio * 2.5)
        + 0.20 * min(1.0, header_score)
        + 0.15 * size_score
    )
    return round(score, 4)


def token_signature(rows: Sequence[Sequence[str]]) -> set[str]:
    tokens: set[str] = set()
    for row in rows[:40]:
        for cell in row[:20]:
            for token in re.findall(r"[A-Za-zÀ-ÿ0-9]+", normalize_cell(cell).casefold()):
                if len(token) >= 2:
                    tokens.add(token)
    return tokens


def table_similarity(left: Sequence[Sequence[str]], right: Sequence[Sequence[str]]) -> float:
    a = token_signature(left)
    b = token_signature(right)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def deduplicate(candidates: list[Candidate], similarity_threshold: float = 0.72) -> list[Candidate]:
    kept: list[Candidate] = []
    for candidate in sorted(candidates, key=lambda item: item.score, reverse=True):
        duplicate = any(
            candidate.page_number == other.page_number
            and table_similarity(candidate.rows, other.rows) >= similarity_threshold
            for other in kept
        )
        if not duplicate:
            kept.append(candidate)
    return sorted(kept, key=lambda item: (item.page_number, -item.score))


def classify_page(plumber_page, fitz_page) -> str:
    words = fitz_page.get_text("words")
    images = fitz_page.get_images(full=True)
    text_length = len((plumber_page.extract_text() or "").strip())
    if words and images:
        return "mixed"
    if words or text_length > 20:
        return "text"
    if images:
        return "image"
    return "sparse"


def extract_pdfplumber(page, page_number: int) -> list[Candidate]:
    """Try line-based extraction first, then use text alignment only as fallback."""
    for strategy, settings in (("lines", LINE_SETTINGS), ("text", TEXT_SETTINGS)):
        candidates: list[Candidate] = []
        try:
            raw_tables = page.extract_tables(settings) or []
        except Exception as exc:  # defensive: malformed PDFs can break one strategy
            LOGGER.warning("Page %d strategy %s failed: %s", page_number, strategy, exc)
            continue

        for raw in raw_tables:
            cleaned = clean_table(raw)
            if not cleaned:
                continue
            candidate = Candidate(page_number=page_number, strategy=strategy, rows=cleaned)
            candidate.score = score_table(cleaned)
            if candidate.score >= 0.20:
                candidates.append(candidate)

        # A bordered table is generally more reliable than the text-alignment
        # fallback. Avoid keeping a malformed text reconstruction of the same
        # physical table when line extraction already succeeded.
        if candidates:
            return candidates
    return []


def words_to_rows(words: Iterable[tuple], y_tolerance: float = 4.0) -> list[list[str]]:
    """Reconstruct a simple table from positioned words."""
    normalized = []
    for word in words:
        if len(word) < 5:
            continue
        x0, y0, x1, y1, text = word[:5]
        text = normalize_cell(text)
        if text:
            normalized.append((float(x0), float(y0), float(x1), float(y1), text))
    if not normalized:
        return []

    normalized.sort(key=lambda item: (item[1], item[0]))
    line_groups: list[list[tuple[float, float, float, float, str]]] = []
    for word in normalized:
        center_y = (word[1] + word[3]) / 2
        if not line_groups:
            line_groups.append([word])
            continue
        previous_centers = [((item[1] + item[3]) / 2) for item in line_groups[-1]]
        if abs(center_y - statistics.median(previous_centers)) <= y_tolerance:
            line_groups[-1].append(word)
        else:
            line_groups.append([word])

    rows: list[list[str]] = []
    for line in line_groups:
        line.sort(key=lambda item: item[0])
        heights = [max(1.0, item[3] - item[1]) for item in line]
        gap_threshold = max(16.0, statistics.median(heights) * 1.8)
        cells: list[str] = []
        current: list[str] = []
        previous_x1: float | None = None
        for x0, _y0, x1, _y1, text in line:
            if previous_x1 is not None and x0 - previous_x1 > gap_threshold:
                cells.append(" ".join(current))
                current = []
            current.append(text)
            previous_x1 = x1
        if current:
            cells.append(" ".join(current))
        if len(cells) >= 2:
            rows.append(cells)

    return rectangularize(rows)


def extract_coordinates(fitz_page, page_number: int) -> list[Candidate]:
    rows = words_to_rows(fitz_page.get_text("words"))
    cleaned = clean_table(rows)
    if not cleaned:
        return []
    candidate = Candidate(page_number=page_number, strategy="coordinates", rows=cleaned)
    candidate.score = score_table(cleaned)
    return [candidate] if candidate.score >= 0.28 else []


def extract_ocr(fitz_page, page_number: int, dpi: int = 220) -> tuple[list[Candidate], str | None]:
    if not OCR_IMPORT_AVAILABLE:
        return [], "OCR requested, but pytesseract/Pillow are not installed."

    try:
        zoom = dpi / 72
        pix = fitz_page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        mode = "RGB" if pix.n == 3 else "RGBA"
        image = Image.frombytes(mode, (pix.width, pix.height), pix.samples)
        data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
        words = []
        for index, text in enumerate(data.get("text", [])):
            text = normalize_cell(text)
            confidence_text = str(data.get("conf", ["-1"])[index])
            try:
                confidence = float(confidence_text)
            except ValueError:
                confidence = -1
            if not text or confidence < 35:
                continue
            x = float(data["left"][index])
            y = float(data["top"][index])
            width = float(data["width"][index])
            height = float(data["height"][index])
            words.append((x, y, x + width, y + height, text))

        rows = words_to_rows(words, y_tolerance=7.0)
        cleaned = clean_table(rows)
        if not cleaned:
            return [], None
        candidate = Candidate(page_number=page_number, strategy="ocr", rows=cleaned)
        candidate.score = score_table(cleaned)
        return ([candidate] if candidate.score >= 0.25 else []), None
    except Exception as exc:
        return [], f"OCR failed on page {page_number}: {exc}"


def safe_sheet_name(name: str, used: set[str]) -> str:
    base = INVALID_SHEET_CHARS.sub("_", name).strip(" '") or "Table"
    base = base[:31]
    candidate = base
    suffix = 2
    while candidate.casefold() in {value.casefold() for value in used}:
        tail = f"_{suffix}"
        candidate = f"{base[:31-len(tail)]}{tail}"
        suffix += 1
    used.add(candidate)
    return candidate


def coerce_excel_value(value: str):
    """Convert plain numeric strings while preserving identifiers and dates as text."""
    text = normalize_cell(value)
    if not text:
        return ""

    if re.fullmatch(r"[-+]?\d+", text) and not (len(text) > 1 and text.startswith("0")):
        try:
            return int(text)
        except ValueError:
            return text

    normalized = text.replace(" ", "").replace("'", "")
    if re.fullmatch(r"[-+]?\d{1,3}(?:,\d{3})*(?:\.\d+)?", normalized):
        try:
            return float(normalized.replace(",", ""))
        except ValueError:
            return text
    if re.fullmatch(r"[-+]?\d+(?:\.\d+)?", normalized):
        try:
            return float(normalized)
        except ValueError:
            return text
    return text


def write_workbook(
    pdf_path: Path,
    output_path: Path,
    page_count: int,
    page_types: dict[str, int],
    candidates: list[Candidate],
    warnings: list[str],
) -> list[ExportedTable]:
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Extraction Summary"

    navy = "17365D"
    teal = "0F6B78"
    light_blue = "D9EAF7"
    light_gray = "E7E6E6"
    white = "FFFFFF"
    thin_gray = Side(style="thin", color="B7C9D6")

    summary.append(["PDF-to-Excel Extraction Summary"])
    summary.merge_cells("A1:F1")
    summary["A1"].font = Font(size=16, bold=True, color=white)
    summary["A1"].fill = PatternFill("solid", fgColor=navy)
    summary["A1"].alignment = Alignment(horizontal="center")
    summary.append(["Source PDF", pdf_path.name])
    summary.append(["Pages", page_count])
    summary.append(["Tables exported", len(candidates)])
    summary.append(["Text pages", page_types.get("text", 0)])
    summary.append(["Mixed pages", page_types.get("mixed", 0)])
    summary.append(["Image pages", page_types.get("image", 0)])
    summary.append(["Sparse pages", page_types.get("sparse", 0)])
    summary.append([])
    summary.append(["Sheet", "Page", "Strategy", "Confidence", "Rows", "Columns"])

    for cell in summary[10]:
        cell.font = Font(bold=True, color=white)
        cell.fill = PatternFill("solid", fgColor=teal)
        cell.alignment = Alignment(horizontal="center")

    used_names = {summary.title}
    exported: list[ExportedTable] = []
    for index, candidate in enumerate(candidates, start=1):
        name = safe_sheet_name(f"T{index:03d}_p{candidate.page_number}_{candidate.strategy[:5]}", used_names)
        sheet = workbook.create_sheet(name)
        headers = candidate.rows[0]
        data_rows = candidate.rows[1:]

        sheet.append(headers)
        for row in data_rows:
            sheet.append([coerce_excel_value(value) for value in row])

        header_fill = PatternFill("solid", fgColor=navy)
        for cell in sheet[1]:
            cell.font = Font(bold=True, color=white)
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = Border(bottom=thin_gray)

        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        sheet.sheet_view.showGridLines = False

        # Add an Excel table only when the extracted range is valid and has unique headers.
        if sheet.max_row >= 2 and sheet.max_column >= 2:
            table_ref = f"A1:{get_column_letter(sheet.max_column)}{sheet.max_row}"
            table_name = f"ExtractedTable{index:03d}"
            excel_table = Table(displayName=table_name, ref=table_ref)
            excel_table.tableStyleInfo = TableStyleInfo(
                name="TableStyleMedium2",
                showFirstColumn=False,
                showLastColumn=False,
                showRowStripes=True,
                showColumnStripes=False,
            )
            sheet.add_table(excel_table)

        for column_index in range(1, sheet.max_column + 1):
            values = [normalize_cell(sheet.cell(row=row_index, column=column_index).value) for row_index in range(1, min(sheet.max_row, 120) + 1)]
            width = min(42, max(10, max((len(line) for value in values for line in value.split("\n")), default=8) + 2))
            sheet.column_dimensions[get_column_letter(column_index)].width = width
        for row in sheet.iter_rows():
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)

        exported_table = ExportedTable(
            sheet_name=name,
            page_number=candidate.page_number,
            strategy=candidate.strategy,
            score=candidate.score,
            rows=len(data_rows),
            columns=len(headers),
        )
        exported.append(exported_table)
        summary.append([
            name,
            candidate.page_number,
            candidate.strategy,
            candidate.score,
            len(data_rows),
            len(headers),
        ])

    if warnings:
        warning_sheet = workbook.create_sheet("Warnings")
        warning_sheet.append(["Warning"])
        warning_sheet["A1"].font = Font(bold=True, color=white)
        warning_sheet["A1"].fill = PatternFill("solid", fgColor="B45F06")
        for warning in warnings:
            warning_sheet.append([warning])
        warning_sheet.column_dimensions["A"].width = 110
        for cell in warning_sheet["A"]:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    summary.freeze_panes = "A11"
    summary.sheet_view.showGridLines = False
    for column, width in {"A": 30, "B": 14, "C": 18, "D": 14, "E": 12, "F": 12}.items():
        summary.column_dimensions[column].width = width
    for row in range(2, 9):
        summary[f"A{row}"].font = Font(bold=True)
        summary[f"A{row}"].fill = PatternFill("solid", fgColor=light_blue)
    for cell in summary[summary.max_row]:
        cell.border = Border(bottom=Side(style="thin", color=light_gray))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(output_path)
    return exported


def convert_pdf(
    pdf_path: str | Path,
    output_path: str | Path | None = None,
    *,
    enable_ocr: bool = False,
    min_confidence: float = 0.24,
) -> ConversionResult:
    source = Path(pdf_path).expanduser().resolve()
    if not source.exists():
        raise FileNotFoundError(f"PDF not found: {source}")
    if source.suffix.lower() != ".pdf":
        raise ValueError(f"Only PDF files are supported: {source.name}")

    output = (
        Path(output_path).expanduser().resolve()
        if output_path
        else source.with_suffix(".xlsx")
    )

    warnings: list[str] = []
    candidates: list[Candidate] = []
    page_types = {"text": 0, "mixed": 0, "image": 0, "sparse": 0}

    LOGGER.info("Converting %s", source)
    with pdfplumber.open(source) as plumber_pdf, fitz.open(source) as fitz_pdf:
        if len(plumber_pdf.pages) != fitz_pdf.page_count:
            warnings.append("The PDF libraries reported different page counts; PyMuPDF count was used.")
        page_count = fitz_pdf.page_count

        for page_index in range(page_count):
            page_number = page_index + 1
            plumber_page = plumber_pdf.pages[page_index]
            fitz_page = fitz_pdf[page_index]
            page_type = classify_page(plumber_page, fitz_page)
            page_types[page_type] += 1
            LOGGER.info("Page %d/%d classified as %s", page_number, page_count, page_type)

            page_candidates: list[Candidate] = []
            if page_type in {"text", "mixed", "sparse"}:
                page_candidates.extend(extract_pdfplumber(plumber_page, page_number))
                # Coordinate reconstruction is useful for borderless tables,
                # but it can turn prose into false columns. Use it only when
                # the structured extractors found nothing reliable.
                if not page_candidates or max(item.score for item in page_candidates) < 0.35:
                    page_candidates.extend(extract_coordinates(fitz_page, page_number))

            if enable_ocr and page_type in {"image", "mixed", "sparse"}:
                ocr_candidates, warning = extract_ocr(fitz_page, page_number)
                page_candidates.extend(ocr_candidates)
                if warning:
                    warnings.append(warning)

            page_candidates = [candidate for candidate in page_candidates if candidate.score >= min_confidence]
            candidates.extend(page_candidates)

    candidates = deduplicate(candidates)
    if not candidates:
        warnings.append(
            "No table passed the confidence threshold. The PDF may contain only prose, be password-protected, "
            "or require OCR. Try --ocr for scanned pages."
        )

    exported = write_workbook(source, output, page_count, page_types, candidates, warnings)
    result = ConversionResult(
        source_pdf=str(source),
        output_excel=str(output),
        page_count=page_count,
        page_types=page_types,
        tables=exported,
        warnings=warnings,
    )

    report_path = output.with_suffix(".extraction.json")
    report_path.write_text(json.dumps(asdict(result), indent=2, ensure_ascii=False), encoding="utf-8")
    LOGGER.info("Created %s with %d table sheets", output, len(exported))
    return result


def iter_pdf_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if path.is_dir():
        return sorted(item for item in path.iterdir() if item.is_file() and item.suffix.lower() == ".pdf")
    return []


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Convert PDF tables to formatted Excel workbooks.")
    parser.add_argument("input", help="Input PDF or folder containing PDF files.")
    parser.add_argument("-o", "--output", help="Output .xlsx path. Valid only for one input PDF.")
    parser.add_argument(
        "--output-dir",
        default="converted_excel",
        help="Output folder for folder/batch conversion (default: converted_excel).",
    )
    parser.add_argument("--ocr", action="store_true", help="Try Tesseract OCR on scanned/image pages.")
    parser.add_argument(
        "--min-confidence",
        type=float,
        default=0.24,
        help="Minimum candidate score between 0 and 1 (default: 0.24).",
    )
    parser.add_argument("--verbose", action="store_true", help="Show detailed extraction logs.")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-8s %(message)s",
    )

    input_path = Path(args.input).expanduser()
    pdf_files = iter_pdf_files(input_path)
    if not pdf_files:
        print(f"No PDF files found at: {input_path}", file=sys.stderr)
        return 2
    if args.output and len(pdf_files) != 1:
        print("--output can only be used when converting one PDF.", file=sys.stderr)
        return 2

    output_dir = Path(args.output_dir).expanduser()
    failures = 0
    for pdf_file in pdf_files:
        destination = Path(args.output) if args.output else output_dir / f"{pdf_file.stem}.xlsx"
        try:
            result = convert_pdf(
                pdf_file,
                destination,
                enable_ocr=args.ocr,
                min_confidence=args.min_confidence,
            )
            print(
                f"OK: {pdf_file.name} -> {destination} "
                f"({len(result.tables)} table sheet(s), {result.page_count} page(s))"
            )
            for warning in result.warnings:
                print(f"  Warning: {warning}")
        except Exception as exc:
            failures += 1
            LOGGER.exception("Could not convert %s", pdf_file)
            print(f"ERROR: {pdf_file.name}: {exc}", file=sys.stderr)

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
