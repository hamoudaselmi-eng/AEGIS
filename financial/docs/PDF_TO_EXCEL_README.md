# PDF-to-Excel converter

The converter accepts table-based PDF documents and creates formatted Excel workbooks. It works independently from the 20-document-to-8-file extraction pipeline.

## Web interface

From the `Project` folder, double-click:

```text
run_pdf_converter.bat
```

Or run:

```powershell
.\venv\Scripts\Activate.ps1
streamlit run src\app.py
```

Upload one or several PDFs, start the conversion, and download the resulting Excel workbook or ZIP.

## Command line

Convert one PDF:

```powershell
python src\pdf_to_excel.py "data\source_documents\12_repair_and_preventive_maintenance_quotation.pdf" -o "output\converted_excel\repair_quote.xlsx"
```

Convert every PDF in the source-document folder:

```powershell
python src\pdf_to_excel.py data\source_documents --output-dir output\converted_excel
```

The converter creates:

- an `Extraction Summary` worksheet;
- one worksheet per detected table;
- a `Warnings` worksheet when needed;
- a JSON audit report for command-line conversions.

## OCR for scanned PDFs

Native-text PDFs work without OCR. For scanned PDFs:

1. Install Tesseract on the computer.
2. Install optional dependencies:

```powershell
pip install -r requirements_ocr_optional.txt
```

3. Enable OCR in the Streamlit page or use:

```powershell
python src\pdf_to_excel.py scanned_document.pdf --ocr
```

OCR results must be reviewed, especially financial amounts and decimal separators.
