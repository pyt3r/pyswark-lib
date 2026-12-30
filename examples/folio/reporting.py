"""Report how far each price sits from its moving average.

This script reads the same catalog as analysis.py and shares no code with it.
"""

from pyswark.folio import Folio, IoModel


def main():
    with Folio.open("inventory.yaml") as folio:
        folio.check({"analysis": dict})
        window = folio.extract("analysis")["window"]
        print(f"Latest close compared with the {window}-day average")
        for record in folio.query(where={"model": IoModel}, order_by="name"):
            name = record.info.name
            close = folio.extract(name)["Close"]
            gap = close.iloc[-1] / close.tail(window).mean() - 1
            source = folio.info(name)
            print(f"  {name}: {gap:+.2%} ({source.metadata['frequency']} data from {source.uri})")


if __name__ == "__main__":
    main()
