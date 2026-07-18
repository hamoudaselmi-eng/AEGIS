# Project — AI Risk-Financing Industrial Case

This is a realistic but fictional industrial case for **Carthage Components Industries S.A.**, Sfax, Tunisia. The project keeps the original 20 source documents, the eight generated MVP files, and the PDF-to-Excel converter.

## Architecture

```text
Project/
├── data/
│   ├── source_documents/       # 20 original Excel, CSV, Word and PDF documents
│   ├── qa_previews/            # PNG previews used only for visual quality checks
│   └── document_manifest.json
├── output/
│   ├── generated_mvp_files/    # 8 essential files + validation report
│   └── converted_excel/        # Excel workbooks created from PDF documents
├── src/
│   ├── extract_to_mvp.py       # converts the 20 documents into the 8 MVP files
│   ├── pdf_to_excel.py         # command-line PDF-to-Excel converter
│   ├── app.py                  # Streamlit PDF upload/download interface
│   ├── kpi_engine.py           # calculates financial and machine-level KPIs
│   ├── kpi_dashboard.py        # visual KPI and strategy dashboard
│   ├── test_converter.py
│   ├── test_kpis.py
│   └── docs/
├── venv/                       # local virtual environment location
├── README.md
├── requirements.txt
├── requirements_ocr_optional.txt
├── setup_venv.bat
├── run_extraction.bat
├── run_pdf_converter.bat
├── run_kpis.bat
├── run_kpi_dashboard.bat
└── convert_all_pdfs.bat
```

## 1. Install the environment

### Windows Command Prompt or PowerShell

Double-click `setup_venv.bat`, or run:

```powershell
cd Project
py -3.11 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Git Bash on Windows

Do not type a `.bat` filename directly. Use the supplied shell launcher:

```bash
bash setup_venv.sh
```

Then run the workflows with:

```bash
bash run_extraction.sh
bash run_kpis.sh
bash run_kpi_dashboard.sh
bash run_pdf_converter.sh
```

The ZIP contains a `venv` placeholder, not preinstalled packages, because virtual environments are specific to the operating system and Python installation.

## 2. Generate the eight MVP files

Double-click:

```text
run_extraction.bat
```

Or run:

```powershell
python src\extract_to_mvp.py
```

Results are written to:

```text
output\generated_mvp_files
```


## 3. Calculate and view the KPIs

`run_extraction.bat` now automatically generates the eight MVP files **and** the KPI outputs.
To recalculate only the KPIs after editing an MVP file, run:

```text
run_kpis.bat
```

From Git Bash:

```bash
bash run_kpis.sh
```

The additional files are written to `output/generated_mvp_files`:

- `financial_kpis.json`
- `machine_kpis.csv`
- `strategy_evaluation.csv`
- `portfolio_ranking.csv`
- `kpi_validation_report.txt`

To open the KPI dashboard, run:

```text
run_kpi_dashboard.bat
```

From Git Bash:

```bash
bash run_kpi_dashboard.sh
```

The dashboard shows factory liquidity, profitability, leverage, credit headroom, machine risk ranking, MTTR, MTBF, availability, expected failure loss, insurance recovery, affordability and strategy comparisons.

## 4. Open the PDF-to-Excel upload interface

Double-click:

```text
run_pdf_converter.bat
```

The Streamlit page allows you to upload one or several PDF files and download their Excel workbooks.

## 5. Convert all PDFs already in the data folder

Double-click:

```text
convert_all_pdfs.bat
```

Or run:

```powershell
python src\pdf_to_excel.py data\source_documents --output-dir output\converted_excel
```

## 6. Optional OCR for scanned PDFs

Install the optional Python dependencies:

```powershell
pip install -r requirements_ocr_optional.txt
```

You must also install the Tesseract desktop application and make it available in the system PATH. Native-text PDFs do not need OCR.

## Main generated files

1. `machine_risk.csv`
2. `asset_register.csv`
3. `maintenance_history.csv`
4. `production_impact.csv`
5. `financial_summary.json`
6. `credit_lines.csv`
7. `insurance_policies.csv`
8. `strategy_quotes.csv`

Additional KPI outputs:

1. `financial_kpis.json`
2. `machine_kpis.csv`
3. `strategy_evaluation.csv`
4. `portfolio_ranking.csv`
5. `kpi_validation_report.txt`

The KPI formulas and assumptions are documented in `src/docs/KPI_REFERENCE.md`.
The code is template-aware. Real factory documents with different headings may require updates to the field mappings in `src/extract_to_mvp.py`. All recommendations remain subject to human approval.
