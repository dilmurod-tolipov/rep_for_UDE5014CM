# Data snapshot - assessed data (window)

- Taken at: 2026-12-06T12:14:13Z
- Collected by commit: `0c2f1d047d84023c94f85ccde8006645a8767fd2` (working tree modified)
- Purpose filter: `assessed` - every observation and every fetch is from an assessed run. Two
  development runs appear because 2,066 listings name one as the run that first saw that
  product; they bring no observations and no fetches, and nothing from them reaches the
  analysis. The file is loadable with foreign keys enforced, which is why they are here.
  *(Wording corrected 2026-12-07; the CSV files and their hashes are unchanged.)*
- Secret reference offers included: no

Every row here was produced by this project's own collectors. `scrape_runs` names the git
commit and host of each run, `fetch_log` holds one row per HTTP request with its status,
size and content hash, and every price observation points at the fetch it came from.

| File | Rows | SHA-256 |
|---|---|---|
| `shops.csv` | 10 | `e97d3e4bdd178c5dc1dbb4aecfb6a5fc587b3f7dcf773e8ed7d43c571a179fc3` |
| `scrape_runs.csv` | 53 | `98d4cd890d67fac62636638f932e0ea17d2a3527c440e6e32dbd72b16d7e1cee` |
| `fetch_log.csv` | 5,590 | `bce8bab9cb82524d8cc827d52bb151ec0612d32a20cd217c8a7c45eac43703ea` |
| `analysis_categories.csv` | 8 | `0d35dec014e7134a9d70bc7b444106806c7592433642adf84d4c6db83e556215` |
| `category_rule_sets.csv` | 1 | `524cafa8a120a2ed6a488390f2c7698d8d6f21f4a94824a3efeed14a3cfa7bdb` |
| `listings.csv` | 2,571 | `614c2c5f10bc3ee68b4057d0ff61b166cd7086e20df3758ce0e2ac844cd8ecea` |
| `price_observations.csv` | 88,583 | `603560ec9487456c40cfca3e2c100f502cec6731f0a184301ce9605044ef591f` |
| `listing_categories.csv` | 2,571 | `2f3ff122a7db9a6a712bd62bac404718b3c22d231b7faee53fd387e9117f0771` |
| `listing_features.csv` | 2,571 | `ade80f5fb19bbaf8fcd8f2f2f06f7eb2e631ffbfb6eb256e352a1b769d02c44f` |
| `rejected_records.csv` | 1,174 | `5ad5d3a9103419e4da9bccc741a5d13752769f815e3cd3377add5f6ecfda0ed0` |
| `data_quality_checks.csv` | 15 | `5de0d689decc32def1dbeb7f00bc7f196dff4d8f03086090598361c36de51698` |
| `pipeline_runs.csv` | 1 | `cd7fc57c9a6990f20c2fa2a104cb723d7306c82284bf25ffd302ece003efab73` |
| `analysis_products.csv` | 2,571 | `9ceadefe6a5a74e6124b17a7cf990396eb50bb6876d22b1b0a4fead5bde72470` |
| `dataset_splits.csv` | 7,580 | `e47453a37fd759cde90d969a4f0c17390931d65b15cd10169d7b7fb9e907fcfe` |
