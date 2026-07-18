# KPI Reference

The KPI engine reads the eight MVP files from `output/generated_mvp_files` and creates four analysis files.

## Financial KPIs

- Working capital = current assets - current liabilities
- Current ratio = current assets / current liabilities
- Quick ratio = (cash + accounts receivable) / current liabilities
- Cash ratio = cash / current liabilities
- Cash runway = cash / average monthly operating cash outflow
- Gross margin = gross profit / revenue
- EBITDA margin = EBITDA / revenue
- Operating margin = EBIT / revenue
- Net profit margin = net profit / revenue
- Maintenance cost ratio = monthly maintenance expense / monthly revenue
- Insurance cost ratio = monthly insurance expense / monthly revenue
- Free cash flow = operating cash flow - capital expenditure
- Capex coverage = operating cash flow / capital expenditure
- Interest coverage = EBIT / interest expense
- Simplified DSCR including interest = operating cash flow / (principal repayments + annual interest)
- Debt-to-assets = total debt / total assets
- Debt-to-equity = total debt / equity
- Credit headroom = credit limit - credit used
- Portfolio credit utilization = total credit used / total credit limit

## Maintenance KPIs

- Planned and unplanned maintenance ratios
- MTTR
- Estimated MTBF
- Annualized failure frequency
- Technical availability
- Annualized maintenance cost
- Maintenance cost as a proportion of supported revenue

## Machine risk-financing KPIs

- Gross failure loss
- Expected gross loss over 90 days
- Recoverable insurance amount
- Expected insurance recovery
- Insurance coverage ratio
- Uninsured failure exposure
- Expected uninsured loss over 90 days
- Criticality-adjusted risk priority score
- Post-failure cash and cash runway
- Self-insurance feasibility
- Strategy expected cost and affordability

## Generated files

- `financial_kpis.json`
- `machine_kpis.csv`
- `strategy_evaluation.csv`
- `portfolio_ranking.csv`
- `kpi_validation_report.txt`

The calculations are simplified decision-support estimates. A human must review the inputs, policy wording, financing terms and recommendations before acting.
