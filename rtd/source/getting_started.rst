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


3. Artifact Catalogs with Folio
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Folio keeps the data and settings of a project in one catalog and returns
each one by name. The :doc:`folio` guide covers it in full.

.. code-block:: python

   from pyswark.folio import Folio

   folio = Folio()
   folio.post('pyswark://data/ohlc-jpm.csv.gz', name='JPM')   # a link to a file
   folio.post({'window': 60}, name='analysis')                # an inline value

   print(folio.names())                 # ['JPM', 'analysis']
   prices = folio.extract('JPM')        # a DataFrame
   window = folio.extract('analysis')['window']


4. Persistence with Folio.open
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

``Folio.open()`` opens a ``.db``, ``.pjson``, ``.json``, or ``.yaml`` catalog
and starts an empty one when the file is missing. A SQLite ``.db`` catalog
saves each write immediately, and the other formats are written by
``folio.save()``:

.. code-block:: python

   from pyswark.folio import Folio

   with Folio.open('catalog.pjson') as folio:
       folio.put('pyswark://data/ohlc-jpm.csv.gz', name='JPM')
       folio.put({'window': 60}, name='analysis')
       folio.save()

   with Folio.open('catalog.pjson') as folio:
       print(folio.names())  # ['JPM', 'analysis']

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
   from pyswark.workflow.container.workflow import WorkflowContainer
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

   container = WorkflowContainer.create('./add-multiply', workflow)
   container.add_input('x.pjson', Int(2))
   container.add_input('y.pjson', Int(3))
   container.add_input('z.pjson', Int(4))
   container.add_output('sum.pjson')
   container.add_output('final.pjson')

   Executable(path=container.path).run()
   print(Executable(path=container.path).extractState(['final']))

See :doc:`/api/workflow` for the container and executable APIs.

