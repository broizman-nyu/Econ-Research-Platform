# U.S. Macro Research

## Research conventions

The catalog contains 215 supported U.S. series. Calendar schedules, actual publications, provider availability, stored observations and retrieval checks are separate events. Offline mode reports saved information only. A stored capture can lag the latest release. An agency snapshot without a historical vintage cannot establish what an analyst knew on an earlier date.

The indicators page uses the latest nonmissing observation in the selected display window. Changes require the exact earlier period. Annual comparisons use 12 months, four quarters or 52 weeks. A missing or nonpositive denominator prevents relative growth. Missing dates do not silently extend the comparison horizon. The data tab retains the sample mean, sample standard deviation and range.

| Measurement | Interpretation |
|---|---|
| Quarterly national accounts | Annualized pace equals 100 × ((current / previous)^4 − 1). The level may already be expressed at an annual rate. |
| Seasonally adjusted monthly indices | Three-month annualized pace equals 100 × ((current / three months earlier)^4 − 1). |
| Payrolls | The mean monthly change uses four consecutive levels. Units follow the source. |
| Claims | The average requires four consecutive weeks. |
| Interest rates and yields | 100 times the difference of two observations expressed in percent gives basis points. |
| Shares and published growth | Changes in percentage points. Growth rates are not compounded again. |
| Signed balances | Absolute differences preserve the scale and sign. |

Use Compare to aggregate to a common calendar before transforming. The GDP and CPI example uses year-over-year rates on a shared scale. Independently scaled axes can change the apparent size of movements. Relative paths of percentage levels are sensitive to the base and differ from percentage-point changes. Relationships reports descriptive associations on matched dates. Trends, endogenous policy responses and serial dependence can produce unstable relationships. The regression is not a causal model.

## Vintage research

The selector lists available pairs of explicitly captured GDP vintages. It does not synthesize intervening releases. Each annualized rate uses that vintage's own preceding quarter. The difference between the two unrounded growth rates is expressed in percentage points. Summary statistics always refer to levels, even when the growth chart is selected. Zero represents no revision and is excluded from both directional extrema. The signed mean over all comparable periods and the mean conditional on a revision answer different questions.

For 2026 Q3, compare the [BEA advance estimate](https://www.bea.gov/news/2026/gdp-advance-estimate-3rd-quarter-2026/) and [second estimate](https://www.bea.gov/news/2026/gdp-second-estimate-and-corporate-profits-3rd-quarter-2026/). The stored levels 24,611.077 and 24,665.201 use a common Q2 level of 24,408.011. They imply annualized growth of 3.37% and 4.28%, or +0.91 percentage points, consistent with the published one-decimal figures.

## Reproducible verification

Use a fresh virtual environment in a temporary checkout and run:

```sh
python -m pip install -c requirements-verify.txt .
python -m unittest discover -s tests
```

From outside the checkout, run `econ-research --offline --port 0 --database demo.db` using a new database path. Open the printed loopback URL privately. Expect nine imports on first use. Verify all six routes, inspect a missing observation, change a vintage and compare the underlying observations with the spreadsheet. Exclude the terminal URL, tokens, personal paths and private credentials from screenshots.

The original source launcher retains its own database identity. Installed copies place saved working files beside the selected database. Avoid sharing a database between unrelated projects. For an offline demonstration without modifying an existing database, use a separate SQLite backup and its own working directory.
