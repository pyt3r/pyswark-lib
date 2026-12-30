core - I/O and Models
=====================

The ``core`` module provides fundamental I/O operations and model abstractions.
This is Layer 1, built on top of the ``lib`` layer.

Key Features
------------

- **Unified I/O API**: Read/write any data source with a consistent URI interface
- **URI handling**: Support for file:, python:, http: schemes
- **Model abstractions**: Converters, extractors, and data models

I/O API
-------

The ``io`` submodule reads and writes data at any URI. The scheme picks the
transport (a file, HTTP, or a Python import) and the extension picks the
format.

.. automodule:: pyswark.core.io
   :members: read, write, open, exists, delete, can_read, parse, register_format, register_fetcher, get_format, find_format, Format, CannotOverwrite
   :imported-members:
   :undoc-members:

I/O operations log at ``DEBUG`` on the ``pyswark.core.io`` logger. The older
``pyswark.core.io.api`` module still works and emits a deprecation warning.

URI Schemes
-----------

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * - Scheme
     - Example
     - Description
   * - ``file:``
     - ``file:./data.csv``
     - Local filesystem
   * - ``pyswark:``
     - ``pyswark://data/df.csv``
     - Files shipped with the package
   * - ``python:``
     - ``python://module.Class``
     - Python objects by import path
   * - ``http:``/``https:``
     - ``https://example.com/data.json``
     - Remote URLs
   * - other
     - ``s3://bucket/data.csv``
     - Any filesystem fsspec supports

Usage Examples
--------------

Reading Data
^^^^^^^^^^^^

.. code-block:: python

   from pyswark.core import io

   config = io.read('file:./config.yaml')

   # The extension picks the format, so this returns parsed JSON
   data = io.read('https://example.com/api/data.json')

   # Choose the format explicitly
   data = io.read('https://example.com/api/latest', format='json')

   # Format options (passed to pandas) override individual defaults
   df = io.read('file:./data.csv', nrows=10)

   # Transport options travel separately
   page = io.read('https://example.com', transport={'timeout': 10})
   cls = io.read('python://mymodule.MyClass', transport={'reload': True})

   # Parse inline YAML or JSON text
   settings = io.parse('window: 60')

The longest known extension wins, so ``prices.v2.csv.gz`` is read as gzipped
CSV. URLs without a known extension return text. Reading a missing ``.db``
catalog raises ``FileNotFoundError``.

Writing Data
^^^^^^^^^^^^

.. code-block:: python

   io.write(df, 'file:./output.csv', index=False)
   io.write(model, 'file:./model.pjson')
   io.write(config, 'file:./config.yaml', overwrite=True)

Writing to an existing file raises ``CannotOverwrite`` unless
``overwrite=True``. Local files are replaced atomically, so a failed write
leaves the previous file unchanged.

Other Operations
^^^^^^^^^^^^^^^^

.. code-block:: python

   io.can_read('file:./data.csv')   # True
   io.can_read('')                  # False

   with io.open('data.bin', 'rb') as fp:
       raw = fp.read()

   if io.exists('old.csv'):
       io.delete('old.csv')

Extending I/O
^^^^^^^^^^^^^

.. code-block:: python

   io.register_format(
       'lines',
       read=lambda fp: fp.read().splitlines(),
       write=lambda data, fp: fp.write('\n'.join(data)),
       extensions=['lines'],
   )

   # Any callable taking a URL and returning str or bytes can fetch HTTP
   io.register_fetcher('mirror', lambda url, **options: cached(url))

   from pyswark.util import http_browser  # registers the 'browser' fetcher
   html = io.read('https://example.com', transport={'fetcher': 'browser'})

Filesystems
-----------

.. automodule:: pyswark.core.fsspec
   :members: open, filesystem, resolve, set_credential_provider

Core Models
-----------

The ``models`` submodule provides base classes for data handling, database operations,
and model patterns.

Input/Output Base Classes
^^^^^^^^^^^^^^^^^^^^^^^^^

.. automodule:: pyswark.core.models.xputs
   :members: BaseInputs, BaseOutputs
   :undoc-members:
   :show-inheritance:

Value Models
^^^^^^^^^^^^

Wrap plain Python values, including ``None``, in serializable models:

.. code-block:: python

   from pyswark.core.models import can_wrap, unwrap, wrap

   can_wrap({'window': 60, 'end': None})   # True
   model = wrap({'window': 60, 'end': None})
   model.value                             # {'window': 60, 'end': None}
   unwrap(model)                           # the same value

.. automodule:: pyswark.core.models.values
   :members: wrap, unwrap, can_wrap

Any model with a zero-argument ``extract()`` method satisfies the
``Extractor`` protocol, and GlueDb unwraps it when extracting a record.

.. automodule:: pyswark.core.extractor
   :members: Extractor, is_extractor

Collection Models
^^^^^^^^^^^^^^^^^

Serializable collections that preserve type information. ``Dict`` accepts a
mapping or a list of ``(key, value)`` pairs, and still reads the looser forms
saved by older versions. ``signature()`` works for nested models, sets, and
tuples.

.. automodule:: pyswark.core.models.collection
   :members: List, Dict, Tuple, Set
   :undoc-members:
   :show-inheritance:

Model Patterns
^^^^^^^^^^^^^^

Base classes for different model patterns:

.. automodule:: pyswark.core.models.converter
   :members: ConverterModel
   :undoc-members:
   :show-inheritance:

URI Parsing
^^^^^^^^^^^

``Uri.parse`` turns a string or path into an immutable ``Uri``. An explicit
scheme is always honored, so ``s3://`` and ``memory://`` URIs reach fsspec.
Input without a scheme is a local file unless it starts with ``www.`` or its
host ends in a known top-level domain, as in ``example.com/docs``.

.. code-block:: python

   from pyswark.core.models.uri import Uri

   uri = Uri.parse('http://api:8000/prices.csv.gz?limit=5')
   uri.scheme      # 'http'
   uri.host        # 'api'
   uri.port        # 8000
   uri.path        # '/prices.csv.gz'
   uri.query       # 'limit=5'
   uri.extension   # 'csv.gz'

   Uri.parse('file:./data.csv').location   # 'data.csv'

.. autoclass:: pyswark.core.models.uri.Uri
   :members:
   :undoc-members:

Database Models
^^^^^^^^^^^^^^^

``Db`` is a catalog of named records, held in memory or in a file. ``Db.open``
and ``db.save`` handle SQLite (``.db``), typed JSON (``.pjson``), and plain
``.json`` and ``.yaml``. See :doc:`gluedb` for the details.

.. code-block:: python

   from pyswark.core.models import wrap
   from pyswark.core.models.db import Db
   from pyswark.core.models.record_filter import RecordFilter

   with Db.open('catalog.db') as db:
       db.post(wrap([1, 2]), name='run-prices')
       db.put(wrap([1, 2, 3]), name='run-prices')

       prices = db.get('run-prices').to_model().value
       names = db.names(group='run')

       page = db.query(
           where=RecordFilter(group='run', created_after='2026-01-01'),
           order_by='-created',
           limit=50,
       )
       print(page.total)

       with db.transaction():
           db.put_many(records)

``put`` updates an existing record in place, keeping its ``id`` and
``date_created``. Posting a duplicate name raises ``DuplicateRecordError``.
``post_many`` and ``put_many`` write their records in one batch.
Subclasses set ``allowed_models`` and ``default_model`` and can override
``to_model``, ``default_name``, and ``resolve_name``. See :doc:`gluedb` for an
example. Older method names such as
``getNames`` and ``openCatalog`` still work with a deprecation warning.

.. automodule:: pyswark.core.models.db
   :members: Db, Page, CatalogError, DuplicateRecordError, RecordNotFoundError, ModelNotAllowedError, InvalidCatalogError
   :exclude-members: getByName, deleteByName, getNames, dispose, materializeInMemory, openCatalog, connect, getAll, postAll, getNameList, latestNameInGroup
   :undoc-members:

.. autoclass:: pyswark.core.models.record_filter.RecordFilter
   :members:

.. automodule:: pyswark.core.models.record
   :members: Record
   :undoc-members:
   :show-inheritance:

.. automodule:: pyswark.core.models.info
   :members: Info
   :undoc-members:
   :show-inheritance:

.. automodule:: pyswark.core.models.body
   :members: Body
   :undoc-members:
   :show-inheritance:

Datetime Models
^^^^^^^^^^^^^^^

``Info`` timestamps are aware UTC ``datetime`` values. The ``Datetime`` shape
saved by older versions still loads, and naive values are read as UTC.

:class:`pyswark.ts.datetime.DatetimeList` converts all of its values
to one shared unit and requires them to be in ascending order. See :doc:`ts`
for the full reference.

Primitive Models
^^^^^^^^^^^^^^^^

Type-safe wrappers for primitive values:

.. automodule:: pyswark.core.models.primitive
   :members: Int, Float, String, Bool, Null
   :undoc-members:
   :show-inheritance:

