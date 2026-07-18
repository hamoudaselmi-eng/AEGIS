# Moving from this case to real factory documents

This package models a realistic industrial workflow, but the company and figures are fictional.

## Replace documents gradually

Keep the same filenames and table headings first. Replace one document at a time and rerun the extractor. The validation report will identify broken joins or missing fields.

## Real-world changes normally required

1. Machine identifiers must be standardized across CMMS, ERP, insurance and accounting systems.
2. Financial statements may use different account labels; update `account_map` mappings in `extract_to_mvp.py`.
3. PDF quotations may be scans. Add OCR before `pdfplumber` or request a structured supplier spreadsheet.
4. Insurance wording requires human review. A coverage limit alone does not prove a loss is covered.
5. Customer penalty clauses require legal validation.
6. Debt-service coverage definitions vary by lender and contract.
7. Tax treatment should be confirmed by an accountant.
8. Sensor-derived probabilities should include model version, calibration date and confidence.
9. Store sensitive documents encrypted and use role-based access controls.
10. The AI agent should recommend; an authorized human should approve.

## Recommended production architecture

- Raw document storage with immutable versions
- Extraction service with schema validation
- Master machine-ID mapping table
- Calculation engine with versioned formulas
- Decision engine with affordability constraints
- Human approval workflow and audit trail
