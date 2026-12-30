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
   :members: extract, load, acquire
   :undoc-members:
   :show-inheritance:

Looking up an unknown name raises ``RecordNotFoundError``, a ``KeyError``.
``load`` writes to a record's data source and raises ``TypeError`` for an
inline record. A ``name`` key in an ``IoModel`` dict names the record.

GlueHub Class
-------------

.. autoclass:: pyswark.gluedb.hub.Hub
   :members: extract, load, getFromDb, postToDb, putToDb, deleteFromDb, extractFromDb, acquireFromDb, mergeToDb, toDb
   :undoc-members:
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
   from pyswark.core.models import collection
   from pyswark.core import io

   # Create a new empty database
   db = db.Db()

   # Post records pointing to data sources
   db.post('file:./ohlc-jpm.csv.gz', name='JPM')
   db.post('file:./ohlc-bac.csv.gz', name='BAC')

   # Post inline data (dict, list, etc.). Signature: db.post(obj, name=...)
   db.post(collection.Dict({
       'window': 60,
       'method': 'rolling',
   }), name='config')

   print(db.names())  # ['JPM', 'BAC', 'config']

   # Save the database
   io.write(db, 'file:./my-analysis.pjson')

Persisting with Db.open
^^^^^^^^^^^^^^^^^^^^^^^

``Db.open()`` opens a SQLite catalog file and creates it when it is missing.
Each write is saved immediately:

.. code-block:: python

   from pyswark.gluedb.db import Db
   from pyswark.core.models import wrap

   with Db.open('catalog.gluedb') as db:
       db.post('pyswark://data/ohlc-jpm.csv.gz', name='JPM')
       db.post(wrap({'window': 60}), name='kwargs')

   with Db.open('catalog.gluedb') as db:
       print(db.names())  # ['JPM', 'kwargs']

Group several writes so they succeed or fail together:

.. code-block:: python

   with Db.open('catalog.gluedb') as db:
       with db.transaction():
           db.put(wrap({'window': 30}), name='kwargs')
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

Per-Database Helpers
^^^^^^^^^^^^^^^^^^^^

When a hub entry points at a URI (for example, a ``.gluedb`` file), you can
modify the underlying database and persist changes back to the file using the
convenience helpers:

.. code-block:: python

   from pyswark.gluedb import hub
   from pyswark.core.models import collection

   gluedb_hub = hub.Hub()
   gluedb_hub.post('file:./catalog.gluedb', name='catalog')

   # Post a new record into the underlying GlueDb and overwrite the file
   gluedb_hub.postToDb(
       collection.Dict({'window': 120}),
       'catalog',
       name='kwargs_120',
   )

   # Merge another GlueDb and persist the merged result
   from pyswark.gluedb import db as gluedb

   other = gluedb.Db()
   other.post('extra', 'file:./extra.csv')

   gluedb_hub.mergeToDb(other, 'catalog')

