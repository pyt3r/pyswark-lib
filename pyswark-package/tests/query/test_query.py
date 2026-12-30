import pandas
import pytest
from pyswark.lib.pydantic import ser_des
from pyswark.query.model import Equals, OneOf, QueryAll, QueryAny

RECORDS = [
    {"name": "Aaron Judge", "team": "yankees", "position": "OF"},
    {"name": "Pete Alonso", "team": "mets", "position": "1B"},
    {"name": "Mookie Betts", "team": "dodgers", "position": "OF"},
    {"name": "Francisco Lindor", "team": "mets", "position": "SS"},
]
METS_AND_YANKEES = ["Aaron Judge", "Pete Alonso", "Francisco Lindor"]


@pytest.fixture(params=["list", "dataframe"])
def records(request):
    if request.param == "dataframe":
        return pandas.DataFrame(RECORDS)
    return list(RECORDS)


def result_names(results):
    if isinstance(results, pandas.DataFrame):
        return results["name"].tolist()
    return [row["name"] for row in results]


def collected_rows(results):
    if isinstance(results, pandas.DataFrame):
        return results.reset_index(drop=True).to_dict("records")
    return results


def test_query_all_params_keeps_mets_and_yankees(records):
    query = QueryAll(params={"team": OneOf(["mets", "yankees"])})

    results = query(records)

    assert result_names(results) == METS_AND_YANKEES


def test_query_any_params_keeps_mets_and_yankees(records):
    query = QueryAny(params=[("team", Equals("mets")), ("team", Equals("yankees"))])

    results = query(records)

    assert result_names(results) == METS_AND_YANKEES


def test_query_all_kwargs_keeps_mets_and_yankees(records):
    query = QueryAll(team=OneOf(["mets", "yankees"]))

    results = query(records)

    assert result_names(results) == METS_AND_YANKEES


def test_query_all_params_and_kwargs_requires_both_conditions(records):
    query = QueryAll(params={"team": OneOf(["mets", "yankees"])}, position=Equals("OF"))

    results = query(records)

    assert result_names(results) == ["Aaron Judge"]


def test_query_all_collect_returns_only_requested_fields(records):
    query = QueryAll(team=OneOf(["mets", "yankees"]), position=Equals("OF"), collect="name")

    results = query(records)

    assert collected_rows(results) == [{"name": "Aaron Judge"}]


def test_query_json_round_trip_preserves_the_query():
    query = QueryAll(
        team=OneOf(["mets", "yankees"]),
        position=Equals("OF"),
        collect=["name", "position"],
    )

    restored = ser_des.fromJson(query.toJson())

    assert query == restored
