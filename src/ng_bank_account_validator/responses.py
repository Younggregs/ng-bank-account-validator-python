"""Typed lookup results shared by payment providers."""

from dataclasses import dataclass, field
from typing import Generic, Literal, TypeVar

from .enums import CardBrand, CardType, ValidationErrorCode

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class AccountData:
    account_number: str = field(repr=False)
    account_name: str = field(repr=False)
    bank_code: str | None = None


@dataclass(frozen=True, slots=True)
class CardBinData:
    bin: str = field(repr=False)
    bank: str
    country_code: str
    country_name: str
    brand: CardBrand
    card_type: CardType
    linked_bank_id: int | None = None


@dataclass(frozen=True, slots=True)
class Success(Generic[T]):
    message: str = field(repr=False)
    data: T = field(repr=False)
    status: Literal[True] = field(default=True, init=False)


@dataclass(frozen=True, slots=True)
class Failure:
    message: str = field(repr=False)
    error_code: ValidationErrorCode
    status: Literal[False] = field(default=False, init=False)


AccountValidationResponse = Success[AccountData] | Failure
CardBinResponse = Success[CardBinData] | Failure
