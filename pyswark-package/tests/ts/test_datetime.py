import datetime
import warnings

import numpy as np
import pytest
from pyswark.lib.pydantic import ser_des
from pyswark.ts.datetime import Datetime, DatetimeList


def test_utc_suffix_sets_tzname_and_leaves_dtype_unset():
    model = Datetime("Wednesday, 08-Jan-25 12:30:00 UTC")

    assert model.data == "2025-01-08T12:30:00"
    assert model.tzname == "UTC"
    assert model.dtype is None


def test_explicit_month_dtype_truncates_the_value():
    model = Datetime(data="Wednesday, 08-Jan-25 12:30:00 UTC", dtype="M")

    assert model.data == "2025-01"
    assert model.tzname == "UTC"
    assert model.dtype == "datetime64[M]"


def test_est_suffix_keeps_the_local_clock_time():
    model = Datetime("Wednesday, 08-Jan-25 12:30:00 EST", "m")

    assert model.data == "2025-01-08T12:30"
    assert model.tzname == "EST"
    assert model.dtype == "datetime64[m]"


def test_explicit_tzname_that_disagrees_with_the_suffix_is_rejected():
    with pytest.raises(ValueError, match="Mismatch"):
        Datetime(data="Wednesday, 08-Jan-25 12:30:00 EST", tzname="UTC")


def test_explicit_tzname_applies_when_the_value_has_none():
    model = Datetime(data="Wednesday, 08-Jan-25 12:30:00", dtype="D", tzname="EST")

    assert model.data == "2025-01-08"
    assert model.tzname == "EST"
    assert model.dtype == "datetime64[D]"


def test_year_integer_becomes_a_datetime64():
    model = Datetime(data=2025)

    assert isinstance(model.to_numpy(), np.datetime64)


def test_datetime64_input_is_kept():
    data = np.datetime64("2025-01")

    model = Datetime(data=data)

    assert model.to_numpy() == data


def test_python_datetime_input_is_kept():
    data = datetime.datetime(2025, 1, 1)

    model = Datetime(data=data)

    assert model.to_numpy() == data


def test_zulu_suffix_is_read_as_utc():
    model = Datetime("2025-01-08T12:30:00Z")

    assert model.data.startswith("2025-01-08T12:30:00")
    assert model.tzname == "UTC"


def test_now_returns_a_utc_second():
    model = Datetime.now()

    assert model.tzname == "UTC"
    assert model.dtype == "datetime64[s]"


@pytest.mark.parametrize(
    ("tzname", "expected"),
    [
        ("EST", "2025-01-08T07:30:00"),
        ("PST", "2025-01-08T04:30:00"),
    ],
)
def test_to_timezone_shifts_the_clock_from_utc(tzname, expected):
    model = Datetime(data="Wednesday, 08-Jan-25 12:30:00 UTC")

    converted = model.astimezone(tzname)

    assert str(converted.to_numpy()) == expected
    assert converted.tzname == tzname


def test_to_timezone_from_est_to_pst_keeps_the_same_instant():
    model = Datetime(data="Wednesday, 08-Jan-25 12:30:00 UTC").astimezone("EST")

    converted = model.astimezone("PST")

    assert str(converted.to_numpy()) == "2025-01-08T04:30:00"


def test_dtype_finer_than_the_value_is_rejected():
    with pytest.raises(ValueError, match="mismatching"):
        Datetime(data=2025, dtype="s")


@pytest.mark.parametrize(
    ("dtype", "expected"),
    [
        ("m", "2025-01-08T12:30"),
        ("h", "2025-01-08T12"),
        (np.dtype("<M8[M]"), "2025-01"),
        ("datetime64[Y]", "2025"),
    ],
)
def test_to_dtype_truncates_to_the_requested_unit(dtype, expected):
    model = Datetime(data="Wednesday, 08-Jan-25 12:30:00 UTC")

    converted = model.toDtype(dtype)

    assert str(converted.to_numpy()) == expected


def test_to_dtype_returns_the_same_model_when_the_unit_is_unchanged():
    model = Datetime(data="Wednesday, 08-Jan-25 12:30:00 UTC")

    assert model.toDtype(model.dtype) is model


def test_datetime_round_trips_through_json():
    model = Datetime(data=2025)

    restored = ser_des.fromJson(ser_des.toJson(model))

    assert model.to_numpy() == restored.to_numpy()


@pytest.mark.parametrize(
    "inputs",
    [
        {
            "base": {"data": 2020},
            "periods": np.array([0, 1, 1, 2], dtype="timedelta64[Y]"),
        },
        {"base": Datetime(data=2020), "periods": [0, 1, 1, 2]},
        {"base": {"data": 2020}, "periods": [0, 1, 1, 2]},
    ],
)
def test_datetime_list_applies_year_offsets_to_the_base(inputs):
    model = DatetimeList(inputs=inputs)

    assert list(model.to_numpy().astype(str)) == ["2020", "2021", "2021", "2022"]


def test_month_offsets_on_a_year_base_stay_in_that_year():
    inputs = {
        "base": 2020,
        "periods": np.array([0, 1, 1, 2], dtype="timedelta64[M]"),
    }

    model = DatetimeList(inputs=inputs)

    assert list(model.to_numpy().astype(str)) == ["2020", "2020", "2020", "2020"]


def test_datetime_list_from_a_year_string_base():
    model = DatetimeList(inputs={"base": "2020", "periods": [0, 1]})

    assert list(model.to_numpy().astype(str)) == ["2020", "2021"]


def test_datetime_list_from_base_alone_is_a_single_year():
    model = DatetimeList(inputs={"base": 2020})

    assert list(model.to_numpy().astype(str)) == ["2020"]
    assert list(model.deltas) == [0]


def test_datetime_list_from_years_stores_deltas_from_the_first():
    model = DatetimeList([2020, 2021, 2022, 2022])

    assert model.basedt == np.datetime64("2020", "Y")
    assert list(model.deltas) == [0, 1, 2, 2]
    assert len(model) == 4
    assert model.dtype == "datetime64[Y]"


def test_datetime_list_from_month_array_stores_month_deltas():
    inputs = np.array(["2025-01", "2025-02", "2025-03"], dtype=np.datetime64)

    model = DatetimeList(inputs)

    assert model.basedt == np.datetime64("2025-01", "M")
    assert list(model.deltas) == [0, 1, 2]


def test_datetime_list_rejects_unsorted_periods():
    with pytest.raises(ValueError, match="periods must be sorted"):
        DatetimeList(inputs={"base": 2020, "periods": [2, 1]})


def test_datetime_list_rejects_non_numeric_periods():
    with pytest.raises(TypeError, match="must be int or timedelta"):
        DatetimeList(inputs={"base": 2020, "periods": ["a"]})


def test_datetime_list_round_trips_through_json():
    model = DatetimeList([2020, 2021, 2022, 2023])

    restored = ser_des.fromJson(ser_des.toJson(model))

    assert model.basedt == restored.basedt
    assert list(model.to_numpy()) == list(restored.to_numpy())
    assert list(model.deltas) == list(restored.deltas)


MONTHS = ["2025-01", "2025-02", "2025-03"]


@pytest.mark.parametrize(
    ("method", "unit", "expected", "dtype"),
    [
        ("resample", "M", ["2025-01", "2025-02", "2025-03"], "datetime64[M]"),
        ("astype", "M", ["2025-01", "2025-02", "2025-03"], "datetime64[M]"),
        ("resample", "Y", ["2026", "2026", "2026"], "datetime64[Y]"),
        ("astype", "Y", ["2025", "2025", "2025"], "datetime64[Y]"),
        ("resample", "D", ["2025-01-31", "2025-02-28", "2025-03-31"], "datetime64[D]"),
        ("astype", "D", ["2025-01-01", "2025-02-01", "2025-03-01"], "datetime64[D]"),
        (
            "resample",
            "s",
            ["2025-01-31T23:59:59", "2025-02-28T23:59:59", "2025-03-31T23:59:59"],
            "datetime64[s]",
        ),
    ],
)
def test_month_list_resample_and_astype(method, unit, expected, dtype):
    months = DatetimeList(MONTHS)

    converted = getattr(months, method)(unit)

    assert list(converted.to_numpy().astype(str)) == expected
    assert str(converted.to_numpy().dtype) == dtype


def test_resample_rejects_an_invalid_unit():
    with pytest.raises(ValueError, match="invalid sampling size"):
        DatetimeList(MONTHS).resample(None)


def test_now_emits_no_warnings():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        Datetime.now()


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2024-01-15", datetime.datetime(2024, 1, 15)),
        ("2024-01-15T10", datetime.datetime(2024, 1, 15, 10)),
        ("2024-01-15T10:30:05.123456789", datetime.datetime(2024, 1, 15, 10, 30, 5, 123456)),
    ],
)
def test_to_datetime_returns_a_naive_python_datetime(value, expected):
    assert Datetime(value).to_datetime() == expected


def test_zero_offset_sets_utc():
    assert Datetime("2024-01-15T10:30:00+00:00").tzname == "UTC"


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (["2024-01-01", "2024-01-01T12:00:00"], ["2024-01-01T00:00:00", "2024-01-01T12:00:00"]),
        (
            [datetime.datetime(2024, 1, 1), datetime.datetime(2024, 1, 2, 0, 0, 0, 5)],
            ["2024-01-01T00:00:00.000000", "2024-01-02T00:00:00.000005"],
        ),
        (
            {"base": 2020, "periods": np.array(["2021-03"], dtype="datetime64[M]")},
            ["2021-03"],
        ),
    ],
)
def test_datetime_list_uses_one_unit_for_mixed_inputs(values, expected):
    model = DatetimeList(values)

    assert list(model.to_numpy().astype(str)) == expected
    assert list(ser_des.fromJson(model.toJson()).to_numpy().astype(str)) == expected


def test_datetime_list_rejects_unsorted_list_periods():
    with pytest.raises(ValueError, match="periods must be sorted"):
        DatetimeList({"base": Datetime("2024"), "periods": [3, 1]})


def test_datetime_list_rejects_nat_in_an_array():
    with pytest.raises(ValueError, match="NaT"):
        DatetimeList(np.array(["2024-01-01", "NaT"], dtype="datetime64[s]"))


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2025-01-08T12:00:00", "2025-01-08T07:00:00"),
        ("2025-07-08T12:00:00", "2025-07-08T08:00:00"),
    ],
)
def test_astimezone_follows_daylight_saving(value, expected):
    converted = Datetime(value, tzname="UTC").astimezone("America/New_York")

    assert str(converted.to_numpy()) == expected
    assert converted.astimezone("UTC").to_numpy() == np.datetime64(value)


def test_astimezone_rejects_an_unknown_zone():
    with pytest.raises(ValueError, match="unknown timezone"):
        Datetime("2025-01-08T12:00:00").astimezone("Mars/Olympus")


def test_old_names_still_work_with_a_warning():
    model = Datetime("2025-01-08T12:00:00", tzname="UTC")
    dates = DatetimeList(["2025-01-08"])

    with pytest.warns(DeprecationWarning):
        assert model.dt == model.to_numpy()
    with pytest.warns(DeprecationWarning):
        assert model.datetime == model.to_datetime()
    with pytest.warns(DeprecationWarning):
        assert model.toTimezone("EST") == model.astimezone("EST")
    with pytest.warns(DeprecationWarning):
        assert list(dates.dt) == list(dates.to_numpy())


@pytest.mark.parametrize("model", [Datetime("2025"), DatetimeList(["2025", "2026"])])
def test_data_saved_under_the_old_module_path_loads(model):
    envelope = model.toDict()
    envelope["model"] = f"pyswark.core.models.datetime.{type(model).__name__}"

    assert ser_des.fromDict(envelope).toDict() == model.toDict()
