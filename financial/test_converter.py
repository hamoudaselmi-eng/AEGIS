"""Small validation script using the two PDFs supplied with the case."""

from pathlib import Path

from openpyxl import load_workbook

from pdf_to_excel import convert_pdf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PDF_DIR = ROOT / "data" / "financial_documents"
OUTPUT_DIR = ROOT / "data" / "converted_excel"


def main() -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    pdfs = [
        PDF_DIR / "12_repair_and_preventive_maintenance_quotation.pdf",
        PDF_DIR / "13_replacement_equipment_quotation.pdf",
    ]
    for pdf in pdfs:
        output = OUTPUT_DIR / f"{pdf.stem}.xlsx"
        result = convert_pdf(pdf, output)
        assert output.exists(), output
        workbook = load_workbook(output, read_only=True)
        assert "Extraction Summary" in workbook.sheetnames
        assert len(workbook.sheetnames) >= 2, f"No table sheets generated for {pdf.name}"
        workbook.close()
        print(f"PASS: {pdf.name} -> {len(result.tables)} table sheet(s)")


if __name__ == "__main__":
    main()
