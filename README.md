# U.S. Macro Research

Explore U.S. economic indicators, compare historical releases and trace a chart back to its source observations. The application runs locally in a browser with a Python backend and SQLite storage.

The catalog supports **215 indicators** from FRED/ALFRED, BLS, BEA, Census and the New York Fed. The offline demo includes eight series and a two-vintage real GDP comparison. No API keys are needed for the demo.

![Real GDP in the Indicators workspace, showing quarterly growth and the 2018–2026 history from the bundled August 2026 vintage](docs/indicators.png)

## Run the offline demo

Use Python 3.11 or later in a virtual environment.

```sh
git clone https://github.com/broizman-nyu/Econ-Research-Platform.git
cd Econ-Research-Platform
python -m pip install .
econ-research --offline
```

Open the private localhost link printed in the terminal. Keep the terminal open while you work. To use the source checkout and its existing database, run `python -P scripts/local_app.py --offline` from the repository instead.

## Try a GDP revision

Open **Revisions** in a fresh demo and select July 30 and August 26, 2026. The two vintages cover 34 comparable quarters. Only the estimate for 2026 Q2 changed.

| Real GDP, 2026 Q2 | July 30 | August 26 | Revision |
| --- | ---: | ---: | ---: |
| Level, billions of chained 2017 dollars at an annual rate | 24,270.599 | 24,269.613 | −0.986 |
| Annualized quarterly growth | 1.50% | 1.48% | −0.02 pp |

Switch **Measure** to **Annualized growth (pp)** to see the revision in percentage points. Both estimates round to 1.5% at one decimal place. The [saved observations](data/samples/gdpc1-vintages.json) preserve the difference.

## Workspaces

| Workspace | Research task |
| --- | --- |
| Indicators | Inspect a series, review its calculation and export an Excel workbook, CSV or chart. |
| Compare | Align frequencies, choose an aggregation rule and compare growth, levels or rate changes. |
| Relationships | Examine matched dates, scatterplots, correlation and descriptive regression results. |
| Revisions | Compare real GDP estimates for the same quarter across saved vintages. |
| Release analysis | Compare paths from a common observation date across up to six series. |
| Calendar | Check scheduled releases, publication status and local data coverage. |

## Documentation

- [Live data, provider setup and command-line examples](docs/USAGE.md)
- [Research conventions and verification](docs/RESEARCH.md)
- [Transformations and statistical methods](docs/METHODOLOGY.md)
- [Storage, backups and application architecture](docs/ARCHITECTURE.md)
- [Indicator catalog and metadata](metadata/README.md)

## License and data

The [MIT license](LICENSE) covers the code. Source data and snapshots retain their providers’ terms. Check attribution and redistribution permissions, including the [FRED terms](https://fred.stlouisfed.org/legal/terms-of-use), before sharing data.
