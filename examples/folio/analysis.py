"""Compute a moving average for each ticker listed in the catalog."""

from pyswark.folio import Folio


def moving_averages(folio):
    """Return ``{ticker: series}`` using the window stored in the catalog."""
    folio.check({"analysis": dict})
    settings = folio.extract("analysis")
    return {
        ticker: folio.extract(ticker)["Close"].rolling(settings["window"]).mean().dropna()
        for ticker in settings["tickers"]
    }


def main():
    with Folio.open("inventory.yaml") as folio:
        window = folio.extract("analysis")["window"]
        print(f"{window}-day moving average")
        for ticker, average in moving_averages(folio).items():
            print(f"  {ticker}: {average.iloc[-1]:.2f} on {average.index[-1]:%Y-%m-%d}")


if __name__ == "__main__":
    main()
