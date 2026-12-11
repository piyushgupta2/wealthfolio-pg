from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import available_timezones

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, ValidationInfo, field_validator
from pydantic.alias_generators import to_camel
from pydantic_core import PydanticCustomError

# Matches worldCurrencies in packages/ui/src/lib/currencies.ts.
SUPPORTED_CURRENCIES = frozenset("""
    AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB BRL BSD BTN BWP
    BYN BYR BZD CAD CDF CHF CLP CNY COP CRC CUC CVE CZK DJF DKK DOP DZD EEK EGP ERN ETB EUR FJD
    FKP GBP GEL GHS GIP GMD GNF GQE GTQ GYD HKD HNL HRK HTG HUF IDR ILS INR IQD IRR ISK JMD JOD
    JPY KES KGS KHR KMF KPW KRW KWD KYD KZT LAK LBP LKR LRD LSL LTL LVL LYD MAD MDL MGA MKD MMK
    MNT MOP MRO MUR MVR MWK MXN MYR MZM NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG
    QAR RON RSD RUB SAR SBD SCR SDG SEK SGD SHP SLL SOS SRD SYP SZL THB TJS TMT TND TRY TTD TWD
    TZS UAH UGX USD UYU UZS VEB VND VUV WST XAF XCD XDR XOF XPF YER ZAR ZMK ZWR
""".split())
TIMEZONES = available_timezones()


def validate_currency(value: str) -> str:
    if value not in SUPPORTED_CURRENCIES:
        raise ValueError("Choose a supported currency.")
    return value


def validate_timezone(value: str) -> str:
    if value not in TIMEZONES:
        raise ValueError("Choose a supported IANA timezone.")
    return value


Currency = Annotated[str, AfterValidator(validate_currency)]
Timezone = Annotated[str, AfterValidator(validate_timezone)]
AccountType = Literal["SECURITIES", "CASH", "CREDIT_CARD", "CRYPTOCURRENCY"]
TrackingMode = Literal["TRANSACTIONS", "HOLDINGS", "NOT_SET"]


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class AccountDetails(ApiModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=50)]
    account_type: AccountType
    currency: Currency
    tracking_mode: TrackingMode

    @field_validator("tracking_mode")
    @classmethod
    def validate_tracking_mode(cls, value: TrackingMode, info: ValidationInfo) -> TrackingMode:
        if info.data.get("account_type") == "CREDIT_CARD" and value == "HOLDINGS":
            raise PydanticCustomError("tracking_mode", "Credit cards cannot use holdings tracking.")
        return value


class CreateAccount(AccountDetails):
    id: UUID


class ArchiveAccount(ApiModel):
    is_archived: Annotated[bool, Field(strict=True)]


class Account(CreateAccount, ArchiveAccount):
    pass


class AccountPage(ApiModel):
    items: list[Account]
    next_cursor: str | None = None


class SaveSettings(ApiModel):
    base_currency: Currency
    timezone: Timezone


class Settings(ApiModel):
    base_currency: Currency | None = None
    timezone: Timezone | None = None
