"""What a traveller needs to know about a destination: its currency, its languages, and exchange rates.

Adapted from the travel tools in https://github.com/pydantic/pydantic-flight-planner. That project gets
country facts from REST Countries, whose keyless v3.1 API has been shut down (v5 needs an API key), so
the facts for the 27 EU countries live in a table here instead. Exchange rates still come from
Frankfurter, which is free and needs no key.
"""

from dataclasses import dataclass
from datetime import date
from typing import Final

import httpx2
from pydantic import BaseModel, Field

FRANKFURTER_URL: Final = "https://api.frankfurter.dev/v1/latest"


class CountryInfo(BaseModel):
    """Practical facts about one EU country."""

    country_code: str = Field(description="ISO 3166-1 alpha-2 code, for example CY")
    currency: str = Field(description="ISO 4217 code, for example EUR")
    languages: list[str] = Field(description="Official languages")


# Bulgaria has used the euro since 1 January 2026.
EU_COUNTRIES: Final[dict[str, CountryInfo]] = {
    code: CountryInfo(country_code=code, currency=currency, languages=languages)
    for code, currency, *languages in (
        ("AT", "EUR", "German"),
        ("BE", "EUR", "Dutch", "French", "German"),
        ("BG", "EUR", "Bulgarian"),
        ("CY", "EUR", "Greek", "Turkish"),
        ("CZ", "CZK", "Czech"),
        ("DE", "EUR", "German"),
        ("DK", "DKK", "Danish"),
        ("EE", "EUR", "Estonian"),
        ("ES", "EUR", "Spanish"),
        ("FI", "EUR", "Finnish", "Swedish"),
        ("FR", "EUR", "French"),
        ("GR", "EUR", "Greek"),
        ("HR", "EUR", "Croatian"),
        ("HU", "HUF", "Hungarian"),
        ("IE", "EUR", "Irish", "English"),
        ("IT", "EUR", "Italian"),
        ("LT", "EUR", "Lithuanian"),
        ("LU", "EUR", "Luxembourgish", "French", "German"),
        ("LV", "EUR", "Latvian"),
        ("MT", "EUR", "Maltese", "English"),
        ("NL", "EUR", "Dutch"),
        ("PL", "PLN", "Polish"),
        ("PT", "EUR", "Portuguese"),
        ("RO", "RON", "Romanian"),
        ("SE", "SEK", "Swedish"),
        ("SI", "EUR", "Slovenian"),
        ("SK", "EUR", "Slovak"),
    )
}


def eu_country(country_code: str) -> CountryInfo | None:
    """Return the facts for an EU country, or `None` for a country outside the EU."""
    return EU_COUNTRIES.get(country_code.upper())


class ExchangeRates(BaseModel):
    """What 1 unit of `base` buys in other currencies, using the European Central Bank's reference rates."""

    base: str
    as_of: date = Field(validation_alias="date")
    rates: dict[str, float]


@dataclass(frozen=True, slots=True)
class Frankfurter:
    """Exchange rates from https://frankfurter.dev, on top of a shared HTTP client."""

    http: httpx2.AsyncClient

    async def latest(self, *currencies: str, base: str = "EUR") -> ExchangeRates:
        """Return today's rates from `base` to `currencies`, plus USD and GBP for reference."""
        # Frankfurter rejects a pair like EUR to EUR, so leave the base currency out.
        symbols = sorted(({code.upper() for code in currencies} | {"USD", "GBP"}) - {base})
        response = await self.http.get(FRANKFURTER_URL, params={"base": base, "symbols": ",".join(symbols)})
        response.raise_for_status()
        return ExchangeRates.model_validate_json(response.content)
