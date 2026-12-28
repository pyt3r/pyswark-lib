pyswark
=======


pyswark is a collection of Python tools for serialization, unified I/O, data catalogs, and workflow orchestration.

.. code-block:: bash

    pip install pyswark


From a checkout of this repository, `uv <https://docs.astral.sh/uv/>`_ installs the workspace:

.. code-block:: bash

    make sync


Documentation: https://pyswark-lib.readthedocs.io/en/latest/

People set MAJOR.MINOR in ``pyproject.toml`` with patch ``0``. A release stamps ``MAJOR.MINOR.<UTC stamp>`` on a copy of this package and publishes that wheel.
