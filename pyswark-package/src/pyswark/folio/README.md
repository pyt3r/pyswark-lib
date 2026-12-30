# Folio

Folio is a lightweight artifact registry for Python projects. It keeps one
catalog of the datasets, files, settings, and Python objects a project uses,
and every script reaches them by name.

Without a catalog, each script in a project knows where its inputs live and
how to load them. Folio moves that knowledge into one place. Configuration is
one kind of artifact, stored beside links to the data it applies to.

Folio ships with [pyswark](https://github.com/pyt3r/pyswark-lib):

```bash
pip install pyswark
```

## Before and after

Before, the consumer carries paths and loading details:

```python
import pandas as pd
import yaml

with open("config/analysis.yaml") as fp:
    settings = yaml.safe_load(fp)

prices = pd.read_csv("data/2025/prices.csv", parse_dates=["Date"], index_col="Date")
average = prices["Close"].rolling(settings["window"]).mean()
```

After, those details live in `inventory.yaml`:

```yaml
prices:
  uri: data/2025/prices.csv
  options:
    parse_dates: [Date]
    index_col: Date
analysis:
  window: 60
```

And every consumer asks by name:

```python
from pyswark.folio import Folio

with Folio.open("inventory.yaml") as folio:
    prices = folio.extract("prices")
    settings = folio.extract("analysis")

average = prices["Close"].rolling(settings["window"]).mean()
```

The [example project](https://github.com/pyt3r/pyswark-lib/tree/master/examples/folio)
has two scripts that share one catalog.

## Inline values and links

An inline value is stored in the catalog. A link is an `IoModel` that records
where data lives and how to read it. `extract` returns the usable value for
both, and `get_model` returns the stored definition.

```python
from pyswark.folio import Folio, IoModel

folio = Folio()
folio.post({"window": 60}, name="analysis")
folio.post(IoModel(uri="pyswark://data/ohlc-jpm.csv.gz"), name="prices")

folio.extract("analysis")      # {'window': 60}
folio.extract("prices")        # a pandas DataFrame
folio.get_model("prices").uri  # 'pyswark://data/ohlc-jpm.csv.gz'
```

A `Path`, a dict with a `uri` key, or a string that looks like a readable
location also becomes a link. Relative paths resolve from the working directory.

## Records

- `post` creates a record and raises `DuplicateRecordError` if the name is taken.
- `put` creates or replaces a record and keeps its `id` and creation time.
- Both return the `Record`. A value that cannot be converted writes nothing.
- `delete`, `names`, `query`, `merge`, and `transaction` manage the collection.
- Exact names are case-sensitive. An enum member stands for its `.name`.

## Storage

`Folio.open(path)` accepts `.yaml`, `.json`, `.pjson`, and `.db`. Every catalog
runs on one private SQLite store. A `.db` file saves each write immediately.
The other formats load into memory and are written by `save()`. Plain `.json`
and `.yaml` refuse to save a value that would lose its type.

## Typed catalogs and required records

Subclass `Base` for a domain-specific registry with `allowed_models`,
`default_model`, and hooks for conversion, naming, and extraction. Subclass
`Folio` to keep its handling of links.

```python
class AnalysisCatalog(Folio):
    required = {"prices": IoModel, "analysis": dict}


catalog = AnalysisCatalog()
catalog.put("pyswark://data/ohlc-jpm.csv.gz", name="prices")
catalog.put({"window": 60}, name="analysis")
catalog.check()
```

Writes enforce the declared types. `check()` raises one `CatalogCheckError`
listing every missing or mistyped record.

## Errors

An unknown name raises `RecordNotFoundError`. A record that cannot be
extracted raises an `ExtractError` subclass that names the record and URI:
`ResourceNotFoundError`, `UnsupportedFormatError`, `InvalidRecordError`,
`MissingDependencyError`, or `DecodeError`.

## Inspection and checksums

```python
folio.put(IoModel(uri="pyswark://data/ohlc-bac.csv.gz", metadata={"symbol": "BAC"}), name="bac")
folio.pin("bac")          # store a sha256 checksum of the file
print(folio.info("bac"))  # describe the record without reading the data
folio.verify()            # raise ChecksumMismatchError if pinned data changed
```

This makes Folio a building block for reproducible work. It does not pin your
environment or keep a history of your data.

## Hubs

A `Hub` is a catalog of catalogs. Each entry can use its own file format.

```python
from pyswark.folio import Hub

Folio.from_dict({"JPM": "pyswark://data/ohlc-jpm.csv.gz"}).save("market.db", overwrite=True)
Folio.from_dict({"window": 60}).save("settings.yaml", overwrite=True)

with Hub() as hub:
    hub.put("market.db", name="market")
    hub.put("settings.yaml", name="settings")

    prices = hub.extract("market").extract("JPM")
    with hub.edit("settings") as settings:
        settings.put(120, name="window")
```

Several applications can share one catalog file. Use `.db` when more than one
of them writes.

## More

- [User guide](https://pyswark-lib.readthedocs.io/en/latest/folio.html)
- [API reference](https://pyswark-lib.readthedocs.io/en/latest/api/folio.html)
