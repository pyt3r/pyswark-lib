import subprocess
import sys
from datetime import UTC, datetime

import pytest
from pyswark.core.models import info
from pyswark.ts.datetime import Datetime


def test_info_keeps_the_given_name():
    obj = info.Info(name="stock_prices")

    assert obj.name == "stock_prices"


def test_info_json_round_trip_restores_the_name():
    original = info.Info(name="market_data")

    restored = info.Info.fromJson(original.toJson())

    assert restored.name == original.name
    assert isinstance(restored, info.Info)


def test_info_from_dict_keeps_the_name():
    obj = info.Info(**{"name": "config_settings"})

    assert obj.name == "config_settings"


def test_info_sqlmodel_round_trip_preserves_the_name():
    original = info.Info(name="db_record")

    sql_model = original.asSQLModel()
    restored = sql_model.asModel()

    assert isinstance(sql_model, info.InfoSQLModel)
    assert sql_model.name == "db_record"
    assert isinstance(restored, info.Info)
    assert restored.name == original.name


def test_info_clone_replaces_the_name():
    original = info.Info(name="db_record")

    cloned = original.clone(name="copy")

    assert cloned.name == "copy"
    assert original.name == "db_record"


UTC_NOON = datetime(2024, 1, 15, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    "value",
    [
        "2024-01-15T12:00:00",
        "2024-01-15T12:00:00Z",
        "2024-01-15T07:00:00-05:00",
        datetime(2024, 1, 15, 12),
        {"data": "2024-01-15T12:00:00", "dtype": "datetime64[s]", "tzname": "UTC"},
        {"data": "2024-01-15T07:00:00", "dtype": "datetime64[s]", "tzname": "EST"},
        {"data": "2024-01-15T12", "dtype": "datetime64[h]"},
        Datetime("2024-01-15T12:00:00"),
    ],
)
def test_info_timestamps_are_utc(value):
    created = info.Info(name="x", date_created=value).date_created

    assert created == UTC_NOON
    assert created.tzinfo is UTC


def test_info_reads_a_legacy_year():
    created = info.Info(name="x", date_created={"data": "2024"}).date_created

    assert created == datetime(2024, 1, 1, tzinfo=UTC)


def test_info_timestamps_survive_round_trips():
    original = info.Info(name="x")

    assert info.Info.fromJson(original.toJson()) == original
    assert original.asSQLModel().asModel() == original


def test_info_rejects_an_invalid_timestamp():
    with pytest.raises(ValueError, match="invalid timestamp"):
        info.Info(name="x", date_created="soon")


def test_importing_the_catalog_does_not_import_numpy():
    code = "import sys, pyswark.core.models.db; assert 'numpy' not in sys.modules"
    subprocess.run([sys.executable, "-c", code], check=True)
