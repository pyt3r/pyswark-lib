"""Moving averages from a Folio catalog.

This accompanies the blog post at https://pyt3r.com/intro-to-folio/.
"""

import enum
import importlib.util
from pathlib import Path

from pyswark.core import fsspec
from pyswark.folio import Folio, IoModel

CATALOG = "pyswark://data/sma-example.pjson"


class Names(enum.Enum):
    """The records this example expects."""

    JPM = enum.auto()
    BAC = enum.auto()
    analysis = enum.auto()


def open_catalog() -> Folio:
    """Open the sample catalog that ships with pyswark."""
    return Folio.open(Path(fsspec.resolve(CATALOG)[1]))


def build_catalog() -> Folio:
    """Build the same catalog in memory."""
    folio = Folio()
    for ticker in (Names.JPM, Names.BAC):
        link = IoModel(
            uri=f"pyswark://data/ohlc-{ticker.name.lower()}.csv.gz",
            options={"parse_dates": ["Date"]},
            metadata={"symbol": ticker.name, "frequency": "daily"},
        )
        folio.post(link, name=ticker)
    folio.post({"window": 60}, name=Names.analysis)
    return folio


def tickers(folio: Folio) -> list[str]:
    """Return the names of every linked dataset."""
    return [record.info.name for record in folio.query(where={"model": IoModel})]


def moving_averages(folio: Folio) -> dict:
    """Return the moving average of each ticker's closing price."""
    folio.check({Names.analysis: dict})
    window = folio.extract(Names.analysis)["window"]
    return {
        name: folio.extract(name)["Close"].rolling(window).mean().dropna()
        for name in tickers(folio)
    }


def main():
    with open_catalog() as folio:
        print(folio.names())
        print(folio.info(Names.JPM))

        # get_model() returns the definition; extract() returns the data.
        print(folio.get_model(Names.JPM).uri)
        print(folio.extract(Names.JPM).tail(2))

        averages = moving_averages(folio)
        window = folio.extract(Names.analysis)["window"]

    if importlib.util.find_spec("holoviews") and importlib.util.find_spec("panel"):
        return plot(averages, window)
    return averages


def plot(averages: dict, window: int):
    """Return a dashboard comparing the moving averages."""
    import holoviews as hv
    import panel as pn

    hv.extension("bokeh")
    pn.extension()
    curves = [
        hv.Curve(series, label=f"{name} ({window} days)").opts(tools=["hover"])
        for name, series in averages.items()
    ]
    overlay = hv.Overlay(curves).opts(
        width=800,
        height=400,
        title="Moving average of closing prices",
        xlabel="Date",
        ylabel="Price ($)",
        legend_position="top_left",
        show_grid=True,
    )
    return pn.Column(overlay)


if __name__ == "__main__":
    main()
