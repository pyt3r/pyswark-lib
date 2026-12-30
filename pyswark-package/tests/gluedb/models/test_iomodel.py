import json

import pandas
import pytest
from pyswark.gluedb.models.iomodel import IoModel


def test_read_returns_csv_from_a_file(tmp_path):
    csv_path = tmp_path / "data.csv"
    frame = pandas.DataFrame({"a": [1, 2, 3], "b": [4, 5, 6]})
    frame.to_csv(csv_path, index=True)

    pandas.testing.assert_frame_equal(IoModel(uri=csv_path).read(), frame)


def test_write_replaces_the_same_file(tmp_path):
    csv_path = tmp_path / "output.csv"
    pandas.DataFrame({"x": [1, 2]}).to_csv(csv_path)
    model = IoModel(uri=csv_path)
    updated = pandas.DataFrame({"x": [1, 2], "y": [3, 4]})

    model.write(updated, overwrite=True)

    pandas.testing.assert_frame_equal(model.read(), updated)


def test_target_gives_writes_their_own_location_and_format(tmp_path):
    source = tmp_path / "source.csv"
    dest = tmp_path / "dest"
    pandas.DataFrame({"name": ["Alice", "Bob"], "age": [30, 25]}).to_csv(source)
    model = IoModel(uri=source, target={"uri": dest, "format": "json", "options": {"indent": 2}})

    records = model.read().to_dict("records")
    model.write(records)

    assert json.loads(dest.read_text()) == records


def test_exists_and_delete_follow_the_file(tmp_path):
    model = IoModel(uri=tmp_path / "a.json")
    model.write({"a": 1})

    assert model.exists()
    model.delete()
    assert not model.exists()


def test_empty_fields_are_left_out_when_saving():
    assert IoModel(uri="a.csv").toDict()["contents"] == {"uri": "a.csv"}
    assert IoModel(uri="a", format="json").model_dump() == {"uri": "a", "format": "json"}


def test_legacy_fields_still_load(tmp_path):
    path = tmp_path / "a.json"
    path.write_text("{}")
    legacy = {
        "uri": str(path),
        "datahandler": "json",
        "kw": {},
        "uriWrite": "",
        "datahandlerWrite": "",
        "kwWrite": {"overwrite": True},
    }

    model = IoModel.fromDict({"model": IoModel.getUri(), "contents": legacy})
    model.write({"a": 1})

    assert model.format == "json"
    assert model.read() == {"a": 1}


def test_legacy_http_options_move_to_transport():
    model = IoModel(uri="https://example.com/a.csv", kw={"timeout": 5, "index_col": None})

    assert model.transport == {"timeout": 5}
    assert model.options == {"index_col": None}


def test_deprecated_names_still_work(tmp_path):
    model = IoModel(uri=tmp_path / "a.json")

    with pytest.warns(DeprecationWarning):
        model.load([1])
    with pytest.warns(DeprecationWarning):
        assert model.read() == model.extract() == [1]
