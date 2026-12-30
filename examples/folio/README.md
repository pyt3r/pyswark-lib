# Folio example: one catalog, two scripts

Two independent scripts compute moving averages for JPM and BAC. Neither one
knows where the price files are, how to parse them, or how long the window is.
All of that lives in `inventory.yaml`.

```text
examples/folio/
├── inventory.yaml   # the catalog: links to the data, plus settings
├── data/
│   ├── jpm.csv      # 250 days of closing prices
│   └── bac.csv
├── analysis.py      # prints the latest moving average
└── reporting.py     # compares the latest close with that average
```

## Run it

Run the scripts from this folder. Relative paths in the catalog, such as
`data/jpm.csv`, resolve from the working directory.

```bash
cd examples/folio
uv run python analysis.py
uv run python reporting.py
```

```text
60-day moving average
  JPM: 113.26 on 2018-03-27
  BAC: 31.44 on 2018-03-27
```

## Change the behavior without changing code

Open `inventory.yaml` and change `window: 60` to `window: 120`. Then run both
scripts again. Both pick up the new window:

```text
120-day moving average
  JPM: 107.27 on 2018-03-27
  BAC: 29.51 on 2018-03-27
```

You can make the same change from Python:

```python
from pyswark.folio import Folio

with Folio.open("inventory.yaml") as folio:
    settings = folio.extract("analysis")
    folio.put({**settings, "window": 120}, name="analysis")
    folio.save()
```

Saving rewrites the file, so the comments and ordering in `inventory.yaml`
change. `git checkout inventory.yaml` restores the original.

## Things to try

- Move `data/jpm.csv` and update its `uri` in the catalog. Both scripts keep working.
- Remove `BAC` from `analysis.tickers`. `analysis.py` skips it, and
  `reporting.py` still lists it because that script queries every link.
- Delete the `analysis` entry. `folio.check()` names the missing record.
