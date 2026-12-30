# pyswark

pyswark is a collection of Python tools for serialization, unified I/O, data catalogs, and workflow orchestration.

```bash
pip install pyswark
```

From a checkout of this repository, [uv](https://docs.astral.sh/uv/) installs the workspace:

```bash
make sync
```

Documentation: https://pyswark-lib.readthedocs.io/en/latest/

## Folio

Folio (`pyswark.folio`) is a lightweight artifact registry for Python projects. It keeps datasets, files, and settings in one catalog and returns each one by name.

- [Folio overview](https://github.com/pyt3r/pyswark-lib/blob/master/pyswark-package/src/pyswark/folio/README.md)
- [Folio user guide](https://pyswark-lib.readthedocs.io/en/latest/folio.html)
- [Example project](https://github.com/pyt3r/pyswark-lib/tree/master/examples/folio)

People set MAJOR.MINOR in `pyproject.toml` with patch `0`. A release stamps `MAJOR.MINOR.<UTC stamp>` on a copy of this package and publishes that wheel.
