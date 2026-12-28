# Contributing

You need [uv](https://docs.astral.sh/uv/). From the repository root:

```bash
make sync    # .venv for code and tests, .venv-ide with Jupyter
make test
make lint
make fmt
make build
```

`PKG=pyswark-package` limits `test` to that directory. The distribution is named `pyswark`. The source is in `pyswark-package/src/pyswark/` and imports come from an editable install, so do not set `PYTHONPATH`.

Google Drive integration tests are local only:

```bash
make test-integration
```

Sphinx docs:

```bash
make docs-html
```

Open a pull request against `master`. CI runs ruff, pytest under coverage, and prints the coverage report.

## Releases

Every push to `master` runs the Release workflow. Set MAJOR.MINOR in `pyswark-package/pyproject.toml` with patch `0` before that merge. When the repository variable `PUBLIC_RELEASE` is `true`, Release publishes the wheel to PyPI as `MAJOR.MINOR.<UTC stamp>` and creates the matching `vMAJOR.MINOR.<stamp>` GitHub tag and release. A manual run from another branch builds the wheel and publishes nothing.

PyPI trusted publishing uses the GitHub `pypi` environment.
