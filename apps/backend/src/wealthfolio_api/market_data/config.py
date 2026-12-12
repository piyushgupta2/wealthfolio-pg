import os


def configured_equity_provider():
    provider = os.getenv("WEALTHFOLIO_EQUITY_PROVIDER", "yahoo-finance")
    if provider not in {"yahoo-finance", "twelve-data"}:
        raise ValueError("Choose yahoo-finance or twelve-data as the equity provider.")
    return provider


def configured_nav_provider():
    provider = os.getenv("WEALTHFOLIO_NAV_PROVIDER", "mfapi")
    if provider not in {"mfapi", "amfi"}:
        raise ValueError("Choose mfapi or amfi as the Indian mutual fund provider.")
    return provider


def configured_key():
    return os.getenv("WEALTHFOLIO_TWELVEDATA_KEY", "")
