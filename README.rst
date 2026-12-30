=============================================================
PySwark: my swiss army knife for everyday python
=============================================================

**pyswark** is a collection of Python tools I’ve built and found to be
useful for a wide range of software tasks.
The collection contains tools for serialization, unified I/O, data catalogs,
and workflow orchestration, to name a few.

Documentation may be found on the `Read the Docs`_ page.


.. badges

.. list-table::
    :stub-columns: 1
    :widths: 10 90

    * - docs
      - |docs|
    * - tests
      - |build| |coverage|
    * - package
      - |version| |platform|

.. |docs| image:: https://readthedocs.org/projects/pyswark-lib/badge/?version=latest
    :target: `Read the Docs`_
    :alt: Docs

.. |build| image:: https://github.com/pyt3r/pyswark-lib/actions/workflows/ci.yml/badge.svg
    :alt: Build
    :target: `GitHub Actions`_

.. |coverage| image:: https://img.shields.io/endpoint?url=https://pyt3r.com/pyswark-lib/coverage.json
    :alt: Coverage
    :target: `Coverage report`_

.. |version| image:: https://img.shields.io/pypi/v/pyswark
    :alt: Version
    :target: `PyPI`_

.. |platform| image:: https://img.shields.io/pypi/pyversions/pyswark
    :alt: Python
    :target: `PyPI`_

.. end badges

.. links

.. _GitHub Actions: https://github.com/pyt3r/pyswark-lib/actions
.. _Coverage report: https://pyt3r.com/pyswark-lib/coverage/
.. _PyPI: https://pypi.org/project/pyswark/
.. _Read the Docs: https://pyswark-lib.readthedocs.io/en/latest/

.. end links


Give it a try:

.. code-block:: bash

    $ pip install pyswark


Folio
-----

Folio (``pyswark.folio``) is a lightweight artifact registry for Python
projects. It keeps datasets, files, and settings in one catalog and returns
each one by name.

- `Folio overview <https://github.com/pyt3r/pyswark-lib/blob/master/pyswark-package/src/pyswark/folio/README.md>`_
- `Folio user guide <https://pyswark-lib.readthedocs.io/en/latest/folio.html>`_
- `Example project <https://github.com/pyt3r/pyswark-lib/tree/master/examples/folio>`_
