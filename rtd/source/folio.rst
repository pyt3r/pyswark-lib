Folio
=====

Folio is a lightweight artifact registry for Python projects. It keeps one
catalog of the datasets, files, settings, and Python objects a project uses,
and every script reaches them by name.

In a typical analytics project, each script knows where its own inputs live
and how to load them. The analysis script opens the price CSV, the reporting
script opens the same CSV again, and both repeat the parsing options. Moving
a file or changing a format means editing every consumer. With Folio you
describe each artifact once, in the catalog, and consumers ask for it by name.

Configuration is one kind of artifact. The useful part is that settings and
links to outside data share one interface.

Install it with ``pip install pyswark``. Folio is the ``pyswark.folio``
package.

Before and after
----------------

Without a catalog, the consumer carries the locations and loading details:

.. code-block:: python

   import pandas as pd
   import yaml

   with open("config/analysis.yaml") as fp:
       settings = yaml.safe_load(fp)

   prices = pd.read_csv("data/2025/prices.csv", parse_dates=["Date"], index_col="Date")
   average = prices["Close"].rolling(settings["window"]).mean()

With Folio, those details move into ``inventory.yaml``:

.. code-block:: yaml

   prices:
     uri: data/2025/prices.csv
     options:
       parse_dates: [Date]
       index_col: Date
   analysis:
     window: 60

The consumer only knows the names:

.. code-block:: python

   from pyswark.folio import Folio

   with Folio.open("inventory.yaml") as folio:
       prices = folio.extract("prices")
       settings = folio.extract("analysis")

   average = prices["Close"].rolling(settings["window"]).mean()

A second script reads the same catalog. The
`example project <https://github.com/pyt3r/pyswark-lib/tree/master/examples/folio>`_
shows two scripts sharing one catalog and changing behavior when only the
catalog is edited.

Inline values and links
-----------------------

Every record has a unique name and holds one of two things:

- An **inline value** is stored in the catalog itself. Numbers, strings,
  lists, dicts, and pyswark models are inline.
- A **link** is an :class:`~pyswark.folio.models.iomodel.IoModel`. It records
  where data lives and how to read it. The data stays where it is.

``extract`` hides the difference. ``get_model`` returns the stored definition
when you need to look at it.

.. code-block:: python

   from pyswark.folio import Folio, IoModel

   folio = Folio()
   folio.post({"window": 60}, name="analysis")
   folio.post(
       IoModel(uri="pyswark://data/ohlc-jpm.csv.gz", options={"parse_dates": ["Date"]}),
       name="prices",
   )

   folio.extract("analysis")       # {'window': 60}
   folio.extract("prices")         # a pandas DataFrame
   folio.get_model("prices").uri   # 'pyswark://data/ohlc-jpm.csv.gz'

``pyswark://`` points at sample files that ship with the package. Folio also
builds a link from a ``pathlib.Path``, from a dict with a ``uri`` key, and
from a string it recognizes as readable, such as ``"data/prices.csv"`` or a
URL. To keep a path-like string inline, wrap it with
``pyswark.core.models.wrap``.

An ``IoModel`` has these fields. Empty ones are left out when saved.

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Field
     - Meaning
   * - ``uri``
     - A path, URL, ``python://`` import path, or fsspec URI. Relative paths
       resolve from the working directory.
   * - ``format``
     - The format to use. By default the extension decides. CSV files use
       their first column as the index unless ``index_col`` says otherwise.
   * - ``options``
     - Options for the reader and writer, such as ``parse_dates``.
   * - ``transport``
     - Options for reaching the data, such as HTTP ``headers``.
   * - ``target``
     - A separate location, format, and options for ``write``.
   * - ``metadata``
     - Your own notes about the data.
   * - ``checksum``
     - The expected digest of the file, set by ``pin``.

``folio.write(data, name)`` writes data to a linked location. Replacing an
existing file needs ``overwrite=True``.

Working with records
--------------------

- ``post(obj, name=...)`` creates a record and raises
  ``DuplicateRecordError`` if the name is taken.
- ``put(obj, name=...)`` creates a record or replaces the whole value of an
  existing one. A replacement keeps the record's ``id`` and creation time.
- Both return the stored ``Record``. If the value cannot be converted,
  nothing is written.
- ``delete(name)`` removes a record and returns whether it existed. Linked
  files are left alone.
- ``names()`` lists names in insertion order. ``name in folio`` tests for one.
- ``query(where=...)`` filters by name, model class, or time. For example,
  ``folio.query(where={"model": IoModel})`` returns every link.
- ``with folio.transaction():`` commits a group of writes together.
- ``folio.merge(other)`` copies in the records of another catalog.

Names
~~~~~

Exact lookups are case-sensitive, so ``"JPM"`` and ``"jpm"`` are different
records. The ``name_prefix``, ``name_contains``, and ``group`` filters ignore
ASCII case.

Any method that takes a name also takes an enum member and uses the member's
**name**. ``Names.prices`` means ``"prices"`` whatever its value is. An enum
gives you one list of expected names, editor completion, and an immediate
error for a typo.

.. code-block:: python

   import enum

   class Names(enum.Enum):
       prices = enum.auto()
       analysis = enum.auto()

   folio.extract(Names.analysis)

``folio.enum`` builds an enum from the names currently stored.

Storage
-------

``Folio()`` creates an in-memory catalog. ``Folio.open(path)`` opens a file,
or starts an empty catalog when the file is missing.

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Extension
     - Behavior
   * - ``.yaml``, ``.json``
     - A plain mapping that is easy to edit and review. Links appear as
       entries with a ``uri`` key. Timestamps are not kept.
   * - ``.pjson``
     - Typed JSON that keeps every model type and timestamp.
   * - ``.db``
     - SQLite. Every write is saved immediately.

All four run on the same private SQLite store. A ``.db`` catalog uses its
file directly. The other three are file formats: ``open`` loads them into an
in-memory store and ``save`` writes them back. Leaving a ``with`` block closes
the catalog without saving. One implementation means writes and queries
behave the same in every format, and the test suite runs across all of them.

.. code-block:: python

   with Folio.open("inventory.yaml") as catalog:
       catalog.put({"window": 60}, name="analysis")
       catalog.save()
       catalog.save("inventory.db", overwrite=True)   # a copy in SQLite

If a value would lose its type in ``.json`` or ``.yaml``, such as a tuple or
a custom model, ``save`` raises ``TypeError`` and suggests ``.pjson``.

Typed catalogs
--------------

Subclass :class:`~pyswark.folio.folio.Base` to build a registry for one
domain. ``pyswark.sekrets.db.Db``, the credential store in pyswark, is one.

.. code-block:: python

   from pydantic import Field
   from pyswark.folio import Base
   from pyswark.lib.pydantic import base


   class ModelCard(base.BaseModel):
       family: str
       accuracy: float = Field(ge=0, le=1)


   class ModelRegistry(Base):
       allowed_models = ModelCard   # reject anything else
       default_model = ModelCard    # build one from a dict or YAML text

       def resolve_name(self, name):
           return name.lower()


   registry = ModelRegistry()
   registry.post({"family": "linear", "accuracy": 0.91}, name="Baseline")
   registry.extract("baseline").accuracy   # 0.91

Pydantic validates each card's fields, and the catalog enforces
``allowed_models`` on every write. Because ``default_model`` is set, this
registry can also be saved as ``.json`` or ``.yaml``.

The other hooks are ``to_model`` for custom conversion, ``default_name`` to
derive a name, and ``extract_value`` to decide what ``extract`` returns. A
``.db`` or ``.pjson`` file remembers the subclass that saved it. Open a
``.json`` or ``.yaml`` file through the subclass itself.

Required records
~~~~~~~~~~~~~~~~

Declare the records an application depends on. Each type is a model class, a
plain type such as ``dict``, or a tuple of them. Subclass ``Folio`` when the
catalog should keep turning paths into links.

.. code-block:: python

   class AnalysisCatalog(Folio):
       required = {"prices": IoModel, "analysis": dict}


   catalog = AnalysisCatalog()
   catalog.put("pyswark://data/ohlc-jpm.csv.gz", name="prices")
   catalog.put({"window": 60}, name="analysis")   # put(60, ...) would raise
   catalog.check()

Writes reject the wrong type for a declared name. ``check()`` is a separate,
explicit step, so you can fill an empty catalog one record at a time. It
raises one ``CatalogCheckError`` that lists every missing or mistyped record.
Any catalog accepts the same mapping directly:
``folio.check({"analysis": dict})``. The check looks at the stored records
and does not read linked data.

Errors
------

An unknown name raises ``RecordNotFoundError``. When a record exists but
cannot be extracted, the error is a subclass of ``ExtractError``. Its message
names the record and URI, which are also available as ``.name`` and ``.uri``.
The original exception is in ``.__cause__``.

.. list-table::
   :header-rows: 1
   :widths: 30 22 48

   * - Error
     - Also a
     - Cause
   * - ``RecordNotFoundError``
     - ``KeyError``
     - No record has that name.
   * - ``ResourceNotFoundError``
     - ``FileNotFoundError``
     - The linked file or import does not exist.
   * - ``UnsupportedFormatError``
     - ``ValueError``
     - No format is known for the link.
   * - ``InvalidRecordError``
     - ``ValueError``
     - The stored record, its URI, or its transport is invalid.
   * - ``MissingDependencyError``
     - ``ImportError``
     - A package needed to read the data is not installed.
   * - ``DecodeError``
     - ``ValueError``
     - The data was found but could not be decoded.

.. code-block:: python

   from pyswark.folio import ResourceNotFoundError

   folio.put("missing.csv", name="later")
   try:
       folio.extract("later")
   except ResourceNotFoundError as error:
       print(error)   # cannot extract record 'later' (missing.csv): no such resource
   folio.delete("later")

Other failures, such as a ``TypeError`` from an unknown option or a network
error, keep their original type and gain a note naming the record. Errors
raised by a custom ``extract_value`` hook pass through unchanged.

Inspection, metadata, and checksums
-----------------------------------

``info(name)`` describes a record without reading linked data. It leaves out
inline values and transport options, so it is safe to print for a catalog of
credentials. ``created`` and ``modified`` are ``None`` in ``.json`` and
``.yaml`` catalogs.

.. code-block:: python

   folio.put(
       IoModel(uri="pyswark://data/ohlc-bac.csv.gz", metadata={"symbol": "BAC"}),
       name="bac",
   )
   folio.pin("bac")
   print(folio.info("bac"))
   folio.verify()

A link on its own follows whatever is at its location. ``pin(name)`` records
a ``sha256:`` digest of the file's bytes, and ``verify()`` raises
``ChecksumMismatchError`` if any pinned file has changed since. Pass a name to
verify one record. ``extract`` does not recompute checksums. ``folio.write``
refreshes a checksum that is already pinned. In flat formats, call ``save``
after pinning.

Checksums work for files on local and fsspec filesystems. HTTP URLs,
``python://`` imports, and SQLite catalogs are rejected.

A catalog with pinned inputs is a building block for reproducible work. It
records which inputs and settings a run used and can show that the inputs are
unchanged. Your dependencies and environment still need their own pinning,
and a tool such as DVC is the better fit for keeping a history of datasets.

Hubs
----

A :class:`~pyswark.folio.hub.Hub` is a catalog of catalogs. Use one when a
project outgrows a single file, for example when shared market data and
per-project settings have different owners or change at different rates.

.. code-block:: python

   from pyswark.folio import Hub

   Folio.from_dict({"JPM": "pyswark://data/ohlc-jpm.csv.gz"}).save("market.db", overwrite=True)
   Folio.from_dict({"window": 60}).save("settings.yaml", overwrite=True)

   with Hub.open("project.pjson") as hub:
       hub.put("market.db", name="market")
       hub.put("settings.yaml", name="settings")
       hub.save()

       prices = hub.extract("market").extract("JPM")

       with hub.edit("settings") as settings:
           settings.put(120, name="window")

``hub.extract(name)`` returns a catalog for reading. The hub keeps it open and
reloads a local file that changed. ``hub.edit(name)`` saves once when the
block succeeds and discards the changes if it raises. ``hub.combined()``
merges every catalog into a new one, and a later catalog wins when names
collide.

**Can catalogs use different formats?** Yes. Each entry can be a ``.db``,
``.pjson``, ``.json``, or ``.yaml`` file, or a catalog stored inline in the
hub. A hub whose entries are all links can itself be saved as YAML.

**Can one catalog be shared?** Yes. Several applications and hubs can open
the same file. SQLite catalogs coordinate concurrent writers. Flat files are
rewritten whole, so give each one a single writer.

**Can catalogs reference other catalogs?** A link to a ``.db`` or ``.pjson``
catalog extracts as that catalog. Prefer a hub, which also opens ``.json``
and ``.yaml`` catalogs and manages saving and closing them.

Limits
------

Folio is meant for the artifacts of one project or a small team. Use a
database for joins, aggregation, and many concurrent users, and a
data-versioning tool for dataset history. Loading a ``.db`` or ``.pjson``
catalog imports the classes it names, so open those only from sources you
trust.

See :doc:`api/folio` for the full API.
