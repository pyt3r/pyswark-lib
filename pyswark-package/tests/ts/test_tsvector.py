import numpy as np
import pytest
from pydantic import ValidationError
from pyswark.core.models.datetime import DatetimeList
from pyswark.tensor.tensor import Vector
from pyswark.ts.tsvector import TsVector

LIST_INDEX = ["2025-01", "2025-03", "2025-05", "2025-07", "2025-09", "2025-11"]
LIST_VALUES = [1.1, 3.3, 5.5, 7.7, 9.9, 11.11]
PERIODS = [0, 2, 4, 6, 8, 10]
PERIOD_VALUES = [2.2, 4.4, 6.6, 8.8, 10.10, 12.12]


def index_strings(ts):
    return [str(value) for value in ts.dt]


def test_accepts_a_list_of_month_strings():
    ts = TsVector(index=LIST_INDEX, values=LIST_VALUES)

    assert index_strings(ts) == LIST_INDEX
    np.testing.assert_allclose(ts.values.vector, LIST_VALUES)


def test_accepts_a_base_and_periods_index():
    ts = TsVector(index={"base": "2025-02", "periods": PERIODS}, values=PERIOD_VALUES)

    assert index_strings(ts) == ["2025-02", "2025-04", "2025-06", "2025-08", "2025-10", "2025-12"]
    np.testing.assert_allclose(ts.values.vector, PERIOD_VALUES)


def test_accepts_datetime_list_and_vector_models():
    ts = TsVector(index=DatetimeList(LIST_INDEX), values=Vector(LIST_VALUES))

    assert index_strings(ts) == LIST_INDEX
    np.testing.assert_allclose(ts.values.vector, LIST_VALUES)


def test_rejects_index_and_values_of_different_lengths():
    with pytest.raises(ValidationError, match="lengths must match"):
        TsVector(index=LIST_INDEX, values=LIST_VALUES[:3])
