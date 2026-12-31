// Run with Node.js 22+ and a built checkout of the TypeScript SDK.
import { strict as assert } from "node:assert";
import { writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { resolve } from "node:path";

const require = createRequire(import.meta.url);
const { Nuban } = require(resolve(process.argv[2]));
const weighted = new Map(Nuban.weightedBanks.map(bank => [bank.slug, bank]));
const records = Nuban.banks.map(bank => {
  const entry = weighted.get(bank.slug);
  if (!entry) return bank;
  const { id, oldCode, weight, name } = entry;
  const overrides = { id, oldCode, weight };
  if (name !== bank.name) overrides.name = name;
  return { ...bank, weighted: overrides };
});

assert.deepEqual(
  records.filter(row => row.weighted).map(({ weighted, ...bank }) => ({
    ...bank, ...weighted,
  })),
  Nuban.weightedBanks,
);

writeFileSync(
  new URL("../src/ng_bank_account_validator/data/banks.json", import.meta.url),
  JSON.stringify(records, null, 2) + "\n",
);
