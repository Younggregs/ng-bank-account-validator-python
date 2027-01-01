"""Public identifiers shared with the TypeScript SDK."""

from enum import Enum


class BankProperty(str, Enum):
    SLUG = "SLUG"
    CODE = "CODE"
    OLD_CODE = "OLD_CODE"


class PaymentProvider(str, Enum):
    PAYSTACK = "PAYSTACK"
    FLUTTERWAVE = "FLUTTERWAVE"


class ProviderCodeStatus(Enum):
    """A missing or invalid mapping, distinct from explicit lack of support."""

    UNVERIFIED = "UNVERIFIED"

    def __bool__(self) -> bool:
        return False


class CardType(str, Enum):
    DEBIT = "DEBIT"
    CREDIT = "CREDIT"
    UNKNOWN = "UNKNOWN"


class CardBrand(str, Enum):
    MASTERCARD = "MASTERCARD"
    VERVE = "VERVE"
    VISA = "VISA"
    UNKNOWN = "UNKNOWN"


class ValidationErrorCode(str, Enum):
    INVALID_ACCOUNT_NUMBER = "INVALID_ACCOUNT_NUMBER"
    BANK_NOT_SUPPORTED = "BANK_NOT_SUPPORTED"
    BANK_CODE_UNAVAILABLE = "BANK_CODE_UNAVAILABLE"
    INVALID_BANK_CODE = "INVALID_BANK_CODE"
    INVALID_CARD_BIN = "INVALID_CARD_BIN"
    INVALID_REQUEST_OPTIONS = "INVALID_REQUEST_OPTIONS"
    INVALID_TIMEOUT = "INVALID_TIMEOUT"
    UNSUPPORTED_PROVIDER = "UNSUPPORTED_PROVIDER"
    REQUEST_CANCELLED = "REQUEST_CANCELLED"
    REQUEST_TIMEOUT = "REQUEST_TIMEOUT"
    NETWORK_ERROR = "NETWORK_ERROR"
    AUTHENTICATION_FAILED = "AUTHENTICATION_FAILED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    RATE_LIMITED = "RATE_LIMITED"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    UNKNOWN_ERROR = "UNKNOWN_ERROR"


class BankRetrievalMode(str, Enum):
    OFFLINE = "offline"
    LIVE = "live"
    HYBRID = "hybrid"


class BankMappingStatus(str, Enum):
    VERIFIED = "VERIFIED"
    UNMAPPED = "UNMAPPED"
    AMBIGUOUS = "AMBIGUOUS"
    CONFLICT = "CONFLICT"
