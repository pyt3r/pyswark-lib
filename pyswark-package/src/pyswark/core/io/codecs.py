"""Built-in codecs. Heavy libraries load on first use."""

import json
from typing import Any

import yaml

from pyswark.core.io.registry import register_format


def parse(text: str) -> Any:
    """Parse inline YAML or JSON text.

    A single document is returned as is. Several YAML documents come back as
    a list. Raises ``ValueError`` when the text is neither.
    """
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError:
        pass
    try:
        return list(yaml.safe_load_all(text))
    except yaml.YAMLError:
        pass
    try:
        return json.loads(text)
    except ValueError as exc:
        raise ValueError(f"Unable to parse and read {text!r}") from exc


def _read_csv(fp, **options):
    import pandas

    return pandas.read_csv(fp, **options)


def _write_csv(data, fp, **options):
    data.to_csv(fp, **options)


def _read_csv_gz(fp, **options):
    options.pop("compression", None)  # the stream is already decompressed
    return _read_csv(fp, **options)


def _write_csv_gz(data, fp, **options):
    options.pop("compression", None)
    _write_csv(data, fp, **options)


def _read_parquet(fp, **options):
    import pandas

    return pandas.read_parquet(fp, **options)


def _write_parquet(data, fp, **options):
    data.to_parquet(fp, **options)


def _read_pjson(fp, **options):
    from pyswark.lib.pydantic.ser_des import fromDict

    return fromDict(json.load(fp, **options))


def _write_pjson(data, fp, **options):
    from pyswark.core.io.db_catalog import is_catalog
    from pyswark.lib.pydantic.ser_des import toDict

    envelope = data._envelope() if is_catalog(data) else toDict(data)
    json.dump(envelope, fp, **options)


def _plain(data):
    from pyswark.core.io.db_catalog import is_catalog

    return data.to_dict() if is_catalog(data) else data


def _write_json(data, fp, **options):
    json.dump(_plain(data), fp, **options)


def _write_yaml(data, fp, **options):
    yaml.safe_dump(_plain(data), fp, **options)


def _read_yaml_docs(fp):
    return list(yaml.safe_load_all(fp))


def _write_yaml_docs(data, fp, **options):
    if isinstance(data, dict):
        raise TypeError(f"Cannot write yaml documents for {data=}")
    yaml.safe_dump_all(data, fp, **options)


def _read_text(fp):
    return fp.read()


def _write_text(data, fp):
    fp.write(data)


def _read_catalog(path):
    from pyswark.core.io import db_catalog

    return db_catalog.read(path)


def _write_catalog(data, path):
    from pyswark.core.io import db_catalog

    db_catalog.write(data, path)


_CSV = {"read_defaults": {"index_col": 0}, "write_defaults": {"index": True}}
_JSON = {"write_defaults": {"indent": 2}}

register_format("csv", read=_read_csv, write=_write_csv,
                extensions=["csv"], aliases=["df.csv", "df_csv"], **_CSV)
register_format("csv.gz", read=_read_csv_gz, write=_write_csv_gz, compression="gzip",
                extensions=["csv.gz"], aliases=["df.csv.gz", "df_csv_gz"], **_CSV)
register_format("parquet", read=_read_parquet, write=_write_parquet, binary=True,
                extensions=["parquet"], aliases=["df.parquet", "df_parquet"])
register_format("json", read=json.load, write=_write_json, extensions=["json"], **_JSON)
register_format("pjson", read=_read_pjson, write=_write_pjson, extensions=["pjson"], **_JSON)
register_format("yaml", read=yaml.safe_load, write=_write_yaml,
                extensions=["yaml", "yml", "doc.yaml", "doc.yml"], aliases=["yaml_doc"])
register_format("yaml_docs", read=_read_yaml_docs, write=_write_yaml_docs,
                extensions=["docs.yaml", "docs.yml"])
register_format("text", read=_read_text, write=_write_text,
                extensions=["html", "shtml", "py", "txt", "text", "tex"],
                aliases=["file.text", "url"])
register_format("db", read=_read_catalog, write=_write_catalog, local_path=True,
                extensions=["db", "gluedb"], aliases=["db_catalog"])
