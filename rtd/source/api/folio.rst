folio - Artifact Catalogs
=========================

``pyswark.folio`` is a lightweight artifact registry. Import the public
classes and errors from the package root. The :doc:`/folio` guide explains
how they fit together.

.. code-block:: python

   from pyswark.folio import Base, Folio, Hub, IoModel

Folio
-----

.. autoclass:: pyswark.folio.folio.Folio
   :members: write, pin, verify
   :show-inheritance:

``Folio`` inherits storage, writes, and queries from
:class:`pyswark.core.models.db.Db`:

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Method
     - Behavior
   * - ``open(path)``
     - Open a ``.db``, ``.pjson``, ``.json``, or ``.yaml`` catalog, or start
       an empty one. ``.db`` and ``.pjson`` restore the subclass that saved
       them.
   * - ``save(path=None)``
     - Write back to the opened file, or copy to another path. Replacing a
       different existing file needs ``overwrite=True``.
   * - ``post(obj, name=...)``
     - Create a record and return it. Raises ``DuplicateRecordError``.
   * - ``put(obj, name=...)``
     - Create or replace a record and return it. Keeps ``id`` and
       ``date_created``.
   * - ``delete(name)``
     - Remove a record and return whether it existed.
   * - ``get(name)``
     - Return the raw ``Record``, or ``None``.
   * - ``names()``
     - List names in insertion order.
   * - ``query(where=...)``
     - Return matching records. See
       :class:`pyswark.core.models.record_filter.RecordFilter`.
   * - ``transaction()``
     - Commit or roll back a group of writes.
   * - ``merge(other)``
     - Copy in another catalog's records.
   * - ``from_dict``, ``to_dict``
     - Convert to and from a plain ``{name: value}`` mapping.

Names are case-sensitive. An enum member stands for its ``.name``.

Base and subclassing
--------------------

.. autoclass:: pyswark.folio.folio.Base
   :members: required, extract_value, get_model, extract, info, check

``pyswark.sekrets.db.Db`` is a complete subclass. It accepts only secrets and
builds a generic one from plain input:

.. code-block:: python

   from pyswark import folio
   from pyswark.sekrets.models import base, generic


   class Db(folio.Base):
       allowed_models = base.Sekret
       default_model = generic.Sekret

Override a hook only when these settings are not enough:

.. code-block:: python

   from pyswark.folio import Base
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

IoModel
-------

.. autoclass:: pyswark.folio.models.iomodel.IoModel
   :members: uri, format, options, transport, target, metadata, checksum, read, write, exists, delete

RecordInfo
----------

.. autoclass:: pyswark.folio.info.RecordInfo
   :members: name, kind, type, uri, format, metadata, checksum, created, modified

Errors
------

Every error subclasses :class:`pyswark.core.models.db.CatalogError`.
``pyswark.folio`` also exports ``DuplicateRecordError``,
``RecordNotFoundError``, ``ModelNotAllowedError``, and
``InvalidCatalogError``.

.. automodule:: pyswark.folio.errors
   :members:
   :member-order: bysource
   :show-inheritance:

Hub
---

.. autoclass:: pyswark.folio.hub.Hub
   :members: extract, edit, write, combined, close
   :show-inheritance:

Containers
----------

A container is a directory of named files. ``create`` makes one, ``add_slot``
declares a file, and ``post`` and ``extract`` write and read its value:

.. code-block:: python

   from pyswark.folio.container import SimpleContainer

   with SimpleContainer.create('results') as results:
       results.add_slot('summary.json', {'rows': 10})
       results.add_slots(['a.json', 'b.json'])
       results.post({'x': 1}, 'a')

       print(results.names(), results.extract('summary'), results.slot_path('a'))

.. autoclass:: pyswark.folio.container.simple.SimpleContainer
   :members: add_slot, add_slots, names, extract, post

.. autoclass:: pyswark.folio.container.base.BaseContainer
   :members: create, names, extract, post

.. autoclass:: pyswark.folio.container.base.Base
   :members: slot_path, close, tear_down, tree
