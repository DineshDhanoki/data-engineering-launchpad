# ADR-003: federate restricted data and share approved products

- **Status:** Proposed
- **Decision owners:** Privacy officer, security lead, and architecture council
- **Review date:** 2026-12-06

## Context

Northstar operates in three regions. Company policy keeps restricted EU raw/curated rows in the EU
and prohibits payment credentials in analytics everywhere. Global consumers need marketplace
metrics, but centralizing unrestricted raw data would enlarge breach/outage scope. The team can
support regional data planes only if the global control plane remains metadata-only.

## Options considered

1. **Centralize all data in one region.** Operationally simple but violates scenario policy and
   creates a single regional dependency/blast radius.
2. **Fully isolated regional stacks with no sharing.** Strong isolation but duplicates definitions,
   prevents consistent global products, and complicates executive/finance views.
3. **Federated regional restricted zones plus approved pseudonymous/aggregate products.** Balances
   isolation and global use at the cost of policy, lineage, and regional operational complexity.

## Decision

Keep raw and detailed restricted products in regional data planes with regional keys and identities.
Run validation, minimization, and deletion regionally. A metadata-only global control plane stores
contracts, lineage references, SLO state, and policy—not restricted payloads. Cross-region products
must pass a versioned export contract, pseudonymization/aggregation policy, minimum-group rule,
lineage registration, egress allowlist, and privacy approval.

## Consequences

Positive:

- restricted-data movement and regional outage blast radius are bounded;
- policy is testable at one explicit export boundary;
- global consumers receive consistent, purpose-built products rather than raw access.

Negative/risk:

- regional infrastructure, on-call, keys, and restores are duplicated;
- global aggregates can be stale or inconsistent during a regional outage;
- pseudonymized data can remain sensitive and requires access/retention controls;
- deletion must traverse regional descendants and approved exports.

## Reversal trigger

Reopen if policy/counsel permits centralized restricted processing and two regional exercises show
federation adds more than 30% cost or causes repeated RTO breaches; or if a new jurisdiction requires
stronger isolation. Any reversal requires privacy threat modeling, migration/deletion evidence,
consumer impact analysis, and a tested path back before data moves.
