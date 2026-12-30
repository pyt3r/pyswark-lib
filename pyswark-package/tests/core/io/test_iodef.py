from pathlib import Path

import pytest
from pyswark.core.io.iodef import DEFAULT_STATE_SLOT_EXTENSION, IoDef
from pyswark.lib.pydantic import ser_des


@pytest.mark.parametrize(
    "extension, expected",
    [
        (".csv", "csv"),
        ("", DEFAULT_STATE_SLOT_EXTENSION),
        ("  .yaml  ", "yaml"),
    ],
    ids=["strips-dot", "empty-defaults", "strips-space"],
)
def test_normalized_extension(extension, expected):
    assert IoDef(extension=extension).normalizedExtension() == expected


def test_slot_basename_joins_slot_and_extension():
    assert IoDef(extension="yaml").slotBasename("state_y") == "state_y.yaml"


def test_hub_put_kwargs_includes_handler_and_write_side():
    iodef = IoDef(
        extension="txt",
        datahandler="text",
        kw={"encoding": "utf-8"},
        uriWrite="out.json",
        datahandlerWrite="json",
        kwWrite={"indent": 2},
    )

    assert iodef.hubPutKwargs() == {
        "extension": "txt",
        "datahandler": "text",
        "kw": {"encoding": "utf-8"},
        "uriWrite": "out.json",
        "datahandlerWrite": "json",
        "kwWrite": {"indent": 2},
    }


def test_path_uri_is_stored_as_string():
    iodef = IoDef(uri=Path("slots/state.pjson"))

    assert iodef.uri == "slots/state.pjson"


def test_to_json_round_trip():
    iodef = IoDef(extension="csv", datahandler="df")

    assert ser_des.fromJson(iodef.toJson()) == iodef
