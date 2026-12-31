import { createRequire } from "node:module";
import { resolve } from "node:path";
import { writeFileSync } from "node:fs";

const require = createRequire(import.meta.url);
const root = resolve(process.argv[2]);
const { name, version } = require(resolve(root, "package.json"));
if (name !== "ng-bank-account-validator" || version !== "2.0.0") {
  throw new Error("Expected ng-bank-account-validator@2.0.0");
}
const { Nuban, PaymentProvider, BankProperty, ValidationErrorCode } = require(
  root,
);
const ids = (banks) => banks.map((bank) => bank.id);
const searches = [
  ["GT Bank", {}],
  ["kuda_mfb", {}],
  ["access", { limit: 5 }],
  ["090267", { provider: "PAYSTACK" }],
  ["090267", { provider: "FLUTTERWAVE" }],
  ["diamond", { includeHistorical: true }],
  ["", { hasNubanCode: true }],
].map(([query, options]) => ({
  query,
  options,
  ids: ids(Nuban.searchBanks(query, options)),
}));

const checksums = Nuban.banks
  .filter((b) => b.nubanCode)
  .map((bank, i) => {
    const prefix = bank.nubanCode;
    const serial = String(1457 + i * 127).padStart(9, "0");
    const digit = Nuban.generateCheckDigit(serial, prefix);
    const number = serial + digit;
    return {
      serial,
      prefix,
      digit,
      ids: ids(Nuban.getPossibleNubanBanks(number)),
    };
  });

const weights = { first_bank_of_nigeria: 12, access_bank: 0 };
const ranking = ids(
  Nuban.rankBanks(Nuban.getPossibleNubanBanks("0000014579"), weights),
);
const bank = Nuban.getBank("kuda_microfinance_bank", BankProperty.SLUG);
const lookups = [];
for (const provider of Object.values(PaymentProvider)) {
  const client = new Nuban("dummy", provider);
  const flw = provider === PaymentProvider.FLUTTERWAVE;
  const success = flw ? "success" : true;
  const account = { account_name: "Example", account_number: "0000014579" };
  const card = flw
    ? {
        bin: "001234",
        issuing_country: "Nigeria NG",
        issuer_info: "Example DEBITCLASSIC",
        card_type: "Master Card",
      }
    : {
        bin: "001234",
        country_name: "Nigeria",
        country_code: "ng",
        bank: "Example",
        brand: "Master Card",
        card_type: "Debit",
      };
  for (const [method, status, data, http] of [
    ["account", success, account, 200],
    ["card", success, card, 200],
    ["account", success, { ...account, account_number: "0000000000" }, 200],
    ["card", flw ? "error" : false, null, 200],
    ["account", success, null, 429],
  ]) {
    const payload = { status, message: "Example", data };
    let request;
    globalThis.fetch = async (url, init) => {
      const target = new URL(url);
      request = {
        method: init.method,
        url: target.origin + target.pathname,
        params: Object.fromEntries(target.searchParams),
        body: init.body ? JSON.parse(init.body) : null,
      };
      return Response.json(payload, { status: http });
    };
    const result =
      method === "account"
        ? await client.validateAccount(account.account_number, bank)
        : await client.resolveCardBin(card.bin);
    if (!request) throw new Error("Expected a provider request");
    lookups.push({
      provider,
      method,
      payload,
      http,
      request,
      expected: result.status ? result.data : result.errorCode,
    });
  }
}
const snapshot = {
  version,
  errors: Object.values(ValidationErrorCode),
  checksums,
  searches,
  weights,
  ranking,
  lookups,
};
writeFileSync(
  new URL("../tests/fixtures/sdk.json", import.meta.url),
  JSON.stringify(snapshot, null, 2) + "\n",
);
