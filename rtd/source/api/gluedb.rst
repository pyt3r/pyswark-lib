gluedb - Data Catalogs
======================

The ``gluedb`` module provides data catalog functionality for managing
named collections of data sources. This is Layer 2 of the architecture.

Key Concepts
------------

- **GlueDb**: A database of named records pointing to data sources
- **GlueHub**: A hub containing multiple GlueDb instances
- **Record**: A named entry with URI and extraction settings


GlueDb Class
------------

.. autoclass:: pyswark.gluedb.db.Db
   :members: write
   :show-inheritance:

Looking up an unknown name raises ``RecordNotFoundError``, a ``KeyError``.
``write`` sends data to a record's linked location and raises ``TypeError``
for an inline record. Wrap a value with ``pyswark.core.models.wrap`` to store
text that looks like a path, such as ``"notes.txt"``, inline. The old names
``acquire`` and ``load`` still work with a deprecation warning.

IoModel
-------

.. autoclass:: pyswark.gluedb.models.iomodel.IoModel
   :members: read, write, exists, delete

Links saved with the old ``datahandler``, ``kw``, and ``*Write`` fields still
load.

Subclassing
-----------

.. autoclass:: pyswark.gluedb.db.Base
   :members: extract_value, get_model, extract

``pyswark.sekrets.db.Db`` is a complete subclass. It accepts only secrets and
builds a generic one from plain input:

.. code-block:: python

   from pyswark.gluedb import db
   from pyswark.sekrets.models import base, generic


   class Db(db.Base):
       allowed_models = base.Sekret
       default_model = generic.Sekret

Override a hook only when these settings are not enough:

.. code-block:: python

   from pyswark.gluedb.db import Base
   from pyswark.lib.pydantic import base


   class Ticker(base.BaseModel):
       symbol: str


   class Tickers(Base):
       allowed_models = Ticker

       def to_model(self, obj):
           return obj if isinstance(obj, Ticker) else Ticker(symbol=obj)

       def default_name(self, obj):
           return obj.symbol if isinstance(obj, Ticker) else obj

       def resolve_name(self, name):
           return name.upper()

       def extract_value(self, model):
           return model.symbol

A model outside ``allowed_models`` raises ``ModelNotAllowedError``. An
explicit ``name=`` wins over ``default_name``.

GlueHub Class
-------------

.. autoclass:: pyswark.gluedb.hub.Hub
   :members: extract, edit, write, combined, close
   :show-inheritance:

Usage Examples
--------------

Connecting to an Existing GlueDb
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. code-block:: python

   from pyswark.core import io

   # Connect to a .gluedb file, which may hold SQLite or JSON
   db = io.read('pyswark://data/sma-example.gluedb')

   # View available records
   print(db.names())  # ['JPM', 'BAC', 'kwargs']

   # Extract data by name
   jpm_data = db.extract('JPM')
   print(jpm_data.shape)

Creating a New GlueDb
^^^^^^^^^^^^^^^^^^^^^

.. code-block:: python

   from pyswark.gluedb import db
   from pyswark.core import io

   # Create a new empty database
   db = db.Db()

   # Post records pointing to data sources
   db.post('file:./ohlc-jpm.csv.gz', name='JPM')
   db.post('file:./ohlc-bac.csv.gz', name='BAC')

   # Post inline data (dict, list, etc.). Signature: db.post(obj, name=...)
   db.post({'window': 60, 'method': 'rolling'}, name='config')

   print(db.names())  # ['JPM', 'BAC', 'config']

   # Save the database
   io.write(db, 'file:./my-analysis.pjson')

Opening and Saving
^^^^^^^^^^^^^^^^^^

``Db.open()`` picks the format from the extension and starts an empty catalog
when the file is missing:

- ``.db`` is SQLite. Every write is saved immediately.
- ``.pjson`` keeps every record's type and timestamps.
- ``.json`` and ``.yaml`` hold a plain ``{name: value}`` mapping. An entry
  with a ``uri`` key is a link.
- ``.gluedb`` may be SQLite or typed JSON.

Flat files load into memory, and ``save()`` writes them back:

.. code-block:: python

   from pyswark.gluedb.db import Db

   with Db.open('prices.json') as db:
       db.put(60, name='window')
       db.put({'uri': 'prices.csv'}, name='prices')
       db.query(where={'name_prefix': 'win'})
       db.save()               # back to prices.json
       db.save('prices.db')    # copy to SQLite

Replacing a different existing file needs ``overwrite=True``. Saving to a
plain format raises ``TypeError`` when a value would lose its type, unless you
pass ``format='pjson'``. ``Db.from_dict`` and ``db.to_dict`` convert the same
mapping in memory. ``open`` restores the subclass that saved a ``.db`` or
``.pjson`` file.

Group several writes so they succeed or fail together:

.. code-block:: python

   with Db.open('catalog.db') as db:
       with db.transaction():
           db.put({'window': 30}, name='kwargs')
           db.delete('JPM')

Merging Databases
^^^^^^^^^^^^^^^^^

.. code-block:: python

   from pyswark.gluedb import db

   db1 = db.Db()
   db1.post('file:./data1.csv', name='data1')

   db2 = db.Db()
   db2.post('file:./data2.csv', name='data2')

   # Merge db2 into db1
   db1.merge(db2)
   print(db1.names())  # ['data1', 'data2']

Using GlueHub for Multiple Databases
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. code-block:: python

   from pyswark.gluedb import hub

   gluedb_hub = hub.Hub()
   gluedb_hub.post(market_db, name='market_data')
   gluedb_hub.post(config_db, name='config')

   # Extract a specific database from the hub
   market_db = gluedb_hub.extract('market_data')

Reading and Editing a Catalog in a Hub
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

``hub.extract(name)`` returns a catalog for reading. The hub keeps it open and
reloads the file when it changes. ``with hub.edit(name)`` saves your changes
once when the block succeeds, whether the catalog is inline or in a file:

.. code-block:: python

   from pyswark.gluedb import hub

   with hub.Hub() as gluedb_hub:
       gluedb_hub.post('file:./catalog.pjson', name='catalog')

       window = gluedb_hub.extract('catalog').extract('window')

       with gluedb_hub.edit('catalog') as catalog:
           catalog.put(120, name='window')
           catalog.merge(other)

       everything = gluedb_hub.combined()

Containers
----------

A container is a directory of named files. ``create`` makes one, ``add_slot``
declares a file, and ``post`` and ``extract`` write and read its value:

.. code-block:: python

   from pyswark.gluedb.container import SimpleContainer

   with SimpleContainer.create('results.gluedbc') as results:
       results.add_slot('summary.json', {'rows': 10})
       results.add_slots(['a.json', 'b.json'])
       results.post({'x': 1}, 'a')

       print(results.names(), results.extract('summary'), results.slot_path('a'))

.. autoclass:: pyswark.gluedb.container.simple.SimpleContainer
   :members: add_slot, add_slots, names, extract, post

.. autoclass:: pyswark.gluedb.container.base.BaseContainer
   :members: create, names, extract, post

.. autoclass:: pyswark.gluedb.container.base.Base
   :members: slot_path, close, tear_down, tree
