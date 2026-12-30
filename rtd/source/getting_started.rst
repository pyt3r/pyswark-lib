Getting Started
===============

Installation
------------

Install pyswark with pip:

.. code-block:: bash

   pip install pyswark

From a checkout, uv installs the same package into ``.venv``:

.. code-block:: bash

   make sync



Example Capabilities
--------------------

1. Serialization with Type Preservation
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

A core tenet of pyswark is type-preserving serialization:

.. code-block:: python

   from pydantic import BaseModel
   from pyswark.lib.pydantic import ser_des

   class Character(BaseModel):
       name: str
       role: str

   mulder = Character(name='Fox Mulder', role='FBI Agent')

   # Serialize with embedded type information
   json_data = ser_des.toJson(mulder, indent=2)
   print(json_data)
   # {
   #   "model": "__main__.Character",
   #   "contents": {"name": "Fox Mulder", "role": "FBI Agent"}
   # }

   # Deserialize - no type hint needed!
   restored = ser_des.fromJson(json_data)
   assert type(restored) == Character


2. Unified I/O
^^^^^^^^^^^^^^

Read and write data from any URI:

.. code-block:: python

   from pyswark.core import io

   # Read from local file
   df = io.read('file:./data.csv')

   # Write to file
   io.write(df, 'file:./output.csv')


3. Data Catalogs with GlueDb
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Create and use data catalogs:

.. code-block:: python

   from pyswark.core import io
   from pyswark.core.models import collection

   # Connect to existing catalog
   db = io.read('pyswark://data/sma-example.pjson')
   print(db.names())  # ['JPM', 'BAC', 'kwargs']

   # Extract data by name
   jpm_data = db.extract('JPM')
   kwargs   = db.extract('kwargs')


   # Create a new catalog
   from pyswark.gluedb import db
   new_db = db.Db()
   new_db.post('file:./ohlc-jpm.csv.gz', name='JPM')
   new_db.post(collection.Dict({'window': 60}), name='kwargs')

   # Extract from a new catalog
   new_jpm_data = new_db.extract('JPM')
   new_kwargs   = new_db.extract('kwargs')

   # persist the new catalog
   from pyswark.core import io
   io.write( new_db, 'file:./new.gluedb' )


4. Persistence with Db.open
^^^^^^^^^^^^^^^^^^^^^^^^^^^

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

5. Time Series with DatetimeList and TsVector
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Work with validated time series data:

.. code-block:: python

   from pyswark.ts.datetime import DatetimeList
   from pyswark.ts.tsvector import TsVector

   # Create a DatetimeList from strings
   dates = DatetimeList(['2024-01-01', '2024-01-02', '2024-01-03'])
   print(dates.to_numpy())      # array of datetime64

   # Resample to different time resolution
   monthly = dates.resample('M')  # Convert to monthly resolution (lags to next month)
   print( monthly.to_numpy() ) # array(['2024-02', '2024-02', '2024-02'], dtype='datetime64[M]')

   # Create a time series vector
   ts = TsVector(
      index=['2024-01-01', '2024-01-02', '2024-01-03'],
      values=[100.0, 101.5, 99.8]
   )
   print(ts.to_numpy())          # datetime64 array
   print(ts.values.vector)  # numpy array of values

   # DatetimeList efficiently stores as base + deltas
   dates = DatetimeList([2020, 2021, 2022, 2023])
   print(dates.basedt)   # 2020
   print(dates.deltas)   # [0, 1, 2, 3]

   # Fully serializable
   from pyswark.lib.pydantic import ser_des
   json_str = ser_des.toJson(ts)
   restored = ser_des.fromJson(json_str)


6. Workflow Orchestration
^^^^^^^^^^^^^^^^^^^^^^^^^

Orchestrate multi-step computations with ``StepModel``, ``Workflow``, and
``Executable``:

.. code-block:: python

   from pyswark.core.models.primitive import Int
   from pyswark.workflow.step.model import StepModel
   from pyswark.workflow.step import Step
   from pyswark.workflow.workflow import Workflow
   from pyswark.workflow.container import builder
   from pyswark.workflow.executable.executable import Executable

   class AddModel(StepModel):
      a: int
      b: int
      def execute(self):
         return self.Return({'c': Int(self.a + self.b)})

   class MultiplyModel(StepModel):
      c: int
      factor: int
      def execute(self):
         return self.Return({'product': Int(self.c * self.factor)})

   workflow = Workflow(steps=[
      Step(model=AddModel, inputs={'x': 'a', 'y': 'b'}, outputs={'c': 'sum'}),
      Step(model=MultiplyModel, inputs={'sum': 'c', 'z': 'factor'}, outputs={'product': 'final'}),
   ])

   container = builder.Workflow(path='./add-multiply.gluedbc')
   container.postInput('x.pjson', Int(2))
   container.postInput('y.pjson', Int(3))
   container.postInput('z.pjson', Int(4))
   container.postOutput('sum.pjson')
   container.postOutput('final.pjson')
   container.postWorkflow(workflow)

   Executable(path=container.path).run()
   print(Executable(path=container.path).extractState(['final']))

See :doc:`/api/workflow` for the container and executable APIs.

