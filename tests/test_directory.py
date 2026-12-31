from ng_bank_account_validator import BANKS, WEIGHTED_BANKS, PaymentProvider


def test_snapshot() -> None:
    assert isinstance(BANKS, tuple)
    assert len(BANKS) == len({bank.slug for bank in BANKS}) == 554
    assert len({bank.id for bank in BANKS}) == 554
    assert sum(bank.historical_reason is not None for bank in BANKS) == 45
    assert sum(bank.nuban_code is not None for bank in BANKS) == 32
    for provider, count in (
        (PaymentProvider.PAYSTACK, 184),
        (PaymentProvider.FLUTTERWAVE, 455),
    ):
        assert (
            sum(bank.provider_codes.get(provider) is not None for bank in BANKS)
            == count
        )


def test_directory_codes() -> None:
    banks = {bank.slug: bank for bank in BANKS}
    kuda = banks["kuda_microfinance_bank"]
    assert kuda.aliases == ("Kuda Bank", "Kuda MFB")
    assert kuda.nuban_code == "950211"
    assert kuda.provider_codes[PaymentProvider.PAYSTACK] == "50211"
    assert kuda.provider_codes[PaymentProvider.FLUTTERWAVE] == "090267"
    assert banks["access_diamond_bank"].historical_reason == "merged"


def test_weighted_subset() -> None:
    assert isinstance(WEIGHTED_BANKS, tuple)
    assert len(WEIGHTED_BANKS) == 31
    slugs = {bank.slug for bank in WEIGHTED_BANKS}
    originals = [bank for bank in BANKS if bank.slug in slugs]
    for bank, weighted in zip(originals, WEIGHTED_BANKS, strict=True):
        assert bank.slug == weighted.slug
        assert bank.provider_codes == weighted.provider_codes
        assert bank.old_code is None and bank.weight is None
        assert weighted.old_code and weighted.weight is not None
    assert WEIGHTED_BANKS[0].old_code == "044"
