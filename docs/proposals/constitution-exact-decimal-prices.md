# Proposal: allow exact decimal prices with 4 decimals (constitution MINOR)

**Status**: proposal for the owner. The constitution does not change until the owner approves.
**Source**: spec 001 plan.md, Complexity Tracking, first row.

## Problem

Constitution V says: "Store money as whole cents (integer)." Spec 001 stores raw bar prices as
`DECIMAL(18,4)`, and adjusted prices with 6 decimals in reads.

- US stocks under $1.00 quote in $0.0001 units. Vendor bars have 4 decimal places.
- Whole cents round these prices. The stored data is then not the vendor data, and the quality
  checks and the adjustments use changed values.

`DECIMAL` is an exact type. It has no floating-point error. The rule "use exact decimal types for
quantities" already allows it for quantities, but not for prices.

## Proposed change (MINOR)

Replace the first bullet of principle V with:

> - Store money as an exact value: whole cents (integer) for cash amounts, account balances,
>   orders and fills; an exact `DECIMAL` type with up to 4 decimals for market prices, and up
>   to 6 decimals for split- and dividend-adjusted prices. Use exact decimal types for
>   quantities and option contract math. Use floating point only for derived values, such as
>   indicators, greeks and scores.

## Effect

- Spec 001 then has no deviation in plan.md Complexity Tracking for prices.
- No code change. Orders and fills (specs 010, 011) still use whole cents.
- Version: 1.0.0 → 1.1.0. This is not PATCH, because it changes what a rule requires, not
  only its words. MINOR is proposed: principle V keeps its goal (exact, reproducible money
  values) and its other rules, and the change adds guidance for one kind of value (market
  prices). No existing code or spec stops obeying the constitution. If the owner reads the
  change as a new definition of principle V, the level is MAJOR (2.0.0).

## Affected files (constitution Governance)

- Specifications: spec 001 `plan.md` (Complexity Tracking, first row; Constitution Check,
  row V). Specs 010 and 011 do not change: orders and fills keep whole cents.
- Templates: none. No file in `.specify/templates/` repeats the whole-cents rule.
- Guidance: `docs/HANDOFF.md` section 8 ("money is stored as whole cents") gets the same
  change. `CLAUDE.md` does not state the rule.

## Owner decision

- [ ] Approve: update `.specify/memory/constitution.md`, set the version to 1.1.0, update the
      affected files above, and remove the deviation row from spec 001 plan.md.
- [ ] Reject: keep the deviation in plan.md with its reason.
