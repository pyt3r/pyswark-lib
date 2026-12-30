from pyswark.examples.folio import sma


def test_sma_example_runs():
    assert sma.main() is not None


def test_saved_catalog_matches_the_built_one():
    with sma.open_catalog() as saved, sma.build_catalog() as built:
        assert saved.to_dict() == built.to_dict()
        assert sma.tickers(saved) == ["JPM", "BAC"]
