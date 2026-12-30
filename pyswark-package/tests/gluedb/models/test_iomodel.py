import json

import pandas
from pyswark.gluedb.models.iomodel import IoModel


def test_extract_reads_csv_from_a_file(tmp_path):
    csv_path = tmp_path / "data.csv"
    frame = pandas.DataFrame({"a": [1, 2, 3], "b": [4, 5, 6]})
    frame.to_csv(csv_path, index=True)
    model = IoModel.fromArgs(str(csv_path))

    extracted = model.extract()

    pandas.testing.assert_frame_equal(extracted, frame)


def test_load_writes_csv_to_the_same_file(tmp_path):
    csv_path = tmp_path / "output.csv"
    pandas.DataFrame({"x": [1, 2]}).to_csv(csv_path, index=False)
    model = IoModel.fromArgs(str(csv_path), kwWrite={"overwrite": True})
    updated = pandas.DataFrame({"x": [1, 2], "y": [3, 4]})

    model.load(updated)

    pandas.testing.assert_frame_equal(model.extract(), updated)


def test_extract_and_load_can_use_different_formats(tmp_path):
    source_path = tmp_path / "source.csv"
    dest_path = tmp_path / "dest.json"
    frame = pandas.DataFrame({"name": ["Alice", "Bob"], "age": [30, 25]})
    frame.to_csv(source_path, index=False)
    model = IoModel.fromArgs(
        uri=str(source_path),
        datahandler="",
        uriWrite=str(dest_path),
        datahandlerWrite="json",
        kwWrite={"indent": 2},
    )

    extracted = model.extract()
    records = extracted.to_dict("records")
    model.load(records)

    assert isinstance(extracted, pandas.DataFrame)
    assert json.loads(dest_path.read_text()) == records
