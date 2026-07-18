# AI Risk-Financing Agent - Realistic Industrial Case Package

## Case

- Company: **Carthage Components Industries S.A.**
- Location: **Sfax, Tunisia**
- Currency: **TND**
- Machines: **10**
- Source documents: **20**
- Final MVP files: **8**
- Status: **realistic but entirely fictional**

No real company's confidential records are included. The documents reproduce the formats and cross-document dependencies that a real industrial deployment would encounter.

## Folder structure

```text
carthage_risk_financing_case/
|-- source_documents/          # 20 original business documents
|-- extractor/
|   |-- extract_to_mvp.py      # extraction + transformation + validation pipeline
|   |-- requirements.txt
|   |-- run_extraction.bat
|   `-- run_extraction.sh
|-- generated_mvp_files/       # the 8 generated files + validation report
|-- document_manifest.json
`-- README.md
```

## Install and run

### Windows PowerShell

```powershell
cd carthage_risk_financing_case
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r extractor\requirements.txt
python extractor\extract_to_mvp.py
```

### Windows Git Bash

```bash
cd carthage_risk_financing_case
py -3.11 -m venv .venv
source .venv/Scripts/activate
pip install -r extractor/requirements.txt
python extractor/extract_to_mvp.py
```

## Generated MVP files

1. `machine_risk.csv`
2. `asset_register.csv`
3. `maintenance_history.csv`
4. `production_impact.csv`
5. `financial_summary.json`
6. `credit_lines.csv`
7. `insurance_policies.csv`
8. `strategy_quotes.csv`

The script also creates `validation_report.txt`.

## Extraction approach

The pipeline reads:

- Excel management reports by detecting their real table-header row
- A CMMS-style CSV export
- Word contract and supplier-agreement tables
- PDF repair and replacement quotations

It then joins the records using `machine_id`, calculates useful derived values and validates consistency.

## Important production limitation

This pipeline is **template-aware**, not a universal document-understanding system. In a real deployment:

- different Excel headings require a mapping configuration;
- scanned PDFs require OCR;
- contracts with free-form legal text require legal review and possibly an LLM extraction layer;
- financial and insurance data require authorization, encryption and access controls;
- recommendations must remain subject to human approval.

## Added PDF-to-Excel converter

The folder `pdf_to_excel_converter/` allows you to upload PDF documents and download formatted Excel workbooks without changing the existing 20-document extraction pipeline.

### Start the upload interface on Windows

```powershell
cd pdf_to_excel_converter
.\run_converter.bat
```

### Convert the PDF documents already included in this case

```powershell
cd pdf_to_excel_converter
python pdf_to_excel.py "..\source_documents" --output-dir "converted_excel"
```

See `pdf_to_excel_converter/README.md` for OCR instructions and limitations.
