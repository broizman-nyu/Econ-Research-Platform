# Quantitative & Macroeconomic Methodology

This document summarizes the statistical, time-series, and national-accounting conventions enforced by the platform's calculation modules (`econ_math.py`, `series_math.py`, `transformations.py`, `revisions.py`, and `comparison.py`).

---

## 1. Explicit Time-Series Transformations

All derived transformations operate strictly on **exact calendar lags** within a single vintage or retrieval snapshot. Missing observations break the series without linear interpolation or forward-filling.

| Transformation | Formula | Domain & Unit Convention |
| --- | --- | --- |
| **Period Percent Change** (`mom_pct`, `qoq_pct`, `pct_change`) | $100 \times \left(\frac{X_t}{X_{t-k}} - 1\right)$ | Positive levels ($X_{t-k} > 0$); reported in `%`. |
| **Year-over-Year Percent Change** (`yoy_pct`) | $100 \times \left(\frac{X_t}{X_{t-m}} - 1\right)$, $m \in \{12, 4, 1\}$ | Monthly ($m=12$), Quarterly ($m=4$), Annual ($m=1$); reported in `%`. |
| **Annualized Compounded Growth** (`qoq_annualized_pct`, `mom_annualized_pct`) | $100 \times \left[\left(\frac{X_t}{X_{t-1}}\right)^p - 1\right]$, $p \in \{4, 12\}$ | Compounds single-period pace over $p$ periods per year (`% at annual rate`). |
| **Percentage-Point Change** (`pp_change`, `mom_pp`, `yoy_pp`) | $X_t - X_{t-k}$ | Rate and share series (`%`); reported in `pp` (never relative `%` of a `%`). |
| **Basis-Point Change** (`bp_change`) | $100 \times (X_t - X_{t-k})$ | Interest rates and yields (`%`); reported in `bp`. |
| **Common-Base Index** (`index`) | $100 \times \frac{X_t}{X_{\text{base}}}$ | Requires strictly positive base observation ($X_{\text{base}} > 0$); `Base = 100`. |
| **Rolling Window Statistics** (`rolling_average`, `rolling_std`) | $\bar{X}_w = \frac{1}{w}\sum_{j=0}^{w-1} X_{t-j}$, $s_w = \sqrt{\frac{1}{w-1}\sum (X_{t-j}-\bar{X}_w)^2}$ | Requires all $w$ consecutive native periods to be present; sample denominator ($w - 1$). |

### Guard Against Double-Differencing
Series flagged in `SERIES_REGISTRY.json` with `already_percentage_change = true` (such as BEA published annualized GDP growth `A191RL`) are blocked from secondary percent-growth transformations.

---

## 2. ALFRED Real-Time Vintage Revisions vs. Economic Growth

In `revisions.py` (`GDPC1` Real GDP Vintage Revisions):

$$\text{Signed Revision}_{t}^{(v_1 \to v_2)} = X_{t}^{(v_2)} - X_{t}^{(v_1)}$$

- Compares two official BEA estimates recorded on distinct ALFRED vintage dates ($v_1 < v_2$) for the **same observation quarter $t$**.
- Exact decimal arithmetic (`decimal.Decimal`) is applied directly to the raw published strings so floating-point representation never introduces spurious tenth-of-a-billion discrepancies.
- Metadata compatibility (`id`, `units`, `frequency`, `seasonal_adjustment`) is verified across vintages before subtraction; reference-year benchmark shifts (e.g., Chained 2012 Dollars vs. Chained 2017 Dollars) fail closed rather than subtracting incompatible price bases.

---

## 3. Frequency Conversion & Aggregation Rules

Conversion always executes **from higher to lower frequency** (e.g., Daily/Weekly/Monthly $\to$ Quarterly/Annual) **prior** to any growth or rolling-window transformation:

- **Flow Totals** (e.g., nominal orders/shipments): Period `sum` across complete constituent observations, or `average` when expressed at a seasonally adjusted annual rate (SAAR).
- **Stocks, Rates & Price Indexes** (e.g., CPI, PCE price index, Unemployment Rate, Fed Funds): Arithmetic `average` or `last` (end-of-period) per explicit user or registry specification.
- **Incomplete Calendar Periods**: Excluded by default (`status = incomplete_period`), or explicitly flagged as preliminary when `partial_periods = true`. Quarterly-to-monthly disaggregation is intentionally unsupported.

---

## 4. Multi-Series Measurement Compatibility & NBER Cycle Context

- **Compatibility Gates (`comparison.py`)**: Two indicators share a single native vertical axis only when their output units, economic concept/measure type, seasonal adjustment, annual-rate convention, and population definitions match. Note that chained-dollar BEA NIPA components (e.g., Chained 2017 Dollars) are non-additive and are plotted solely for path comparison, never summed.
- **Bivariate Pair Diagnostics (`saved_pair.py`)**: Exact-date scatterplots pair observations only when both series share the same native frequency family and report observed numeric values on the identical ISO date. Sample Pearson $r$ and OLS ($\hat{\beta}_1, \hat{\beta}_0, R^2$, residual $\sigma$) are reported strictly as descriptive co-movement summaries.
- **NBER Recession Shading (`recession_context.py`)**: Historical U.S. recession bands follow the NBER Business Cycle Dating Committee peak-to-trough chronology (`metadata/US_RECESSIONS.json`).
