"""Streamlit interface for uploading PDFs and downloading converted Excel files."""

from __future__ import annotations

import io
import tempfile
import zipfile
from pathlib import Path

import streamlit as st

from pdf_to_excel import convert_pdf

st.set_page_config(page_title="Project PDF to Excel", page_icon="📄", layout="centered")

st.title("PDF to Excel Converter")
st.caption(
    "Upload financial statements, supplier quotations, insurance schedules or other table-based PDFs. "
    "The converter detects tables and creates a formatted Excel workbook."
)

with st.expander("Extraction options"):
    enable_ocr = st.checkbox(
        "Use OCR for scanned pages",
        value=False,
        help="Requires pytesseract, Pillow and the Tesseract desktop application.",
    )
    min_confidence = st.slider(
        "Minimum table confidence",
        min_value=0.10,
        max_value=0.70,
        value=0.24,
        step=0.01,
        help="Increase this value to reduce false table detections.",
    )

uploads = st.file_uploader(
    "Choose one or more PDF files",
    type=["pdf"],
    accept_multiple_files=True,
)

if uploads and st.button("Convert to Excel", type="primary", use_container_width=True):
    converted: list[tuple[str, bytes, int, list[str]]] = []
    progress = st.progress(0, text="Preparing conversion...")

    with tempfile.TemporaryDirectory(prefix="carthage_pdf_excel_") as temporary_directory:
        temp_dir = Path(temporary_directory)
        for index, upload in enumerate(uploads, start=1):
            progress.progress(
                (index - 1) / len(uploads),
                text=f"Converting {upload.name}...",
            )
            input_path = temp_dir / Path(upload.name).name
            output_path = temp_dir / f"{Path(upload.name).stem}.xlsx"
            input_path.write_bytes(upload.getvalue())

            try:
                result = convert_pdf(
                    input_path,
                    output_path,
                    enable_ocr=enable_ocr,
                    min_confidence=min_confidence,
                )
                converted.append(
                    (
                        output_path.name,
                        output_path.read_bytes(),
                        len(result.tables),
                        result.warnings,
                    )
                )
            except Exception as exc:
                st.error(f"{upload.name}: {exc}")

    progress.progress(1.0, text="Conversion complete.")

    if len(converted) == 1:
        filename, data, table_count, warnings = converted[0]
        st.success(f"Created {filename} with {table_count} extracted table sheet(s).")
        for warning in warnings:
            st.warning(warning)
        st.download_button(
            "Download Excel workbook",
            data=data,
            file_name=filename,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
    elif len(converted) > 1:
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for filename, data, _table_count, _warnings in converted:
                archive.writestr(filename, data)
        st.success(f"Converted {len(converted)} PDF files.")
        st.download_button(
            "Download all Excel workbooks",
            data=zip_buffer.getvalue(),
            file_name="converted_excel_workbooks.zip",
            mime="application/zip",
            use_container_width=True,
        )
