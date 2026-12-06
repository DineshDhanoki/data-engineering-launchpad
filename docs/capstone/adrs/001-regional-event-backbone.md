# ADR-001: use a regional durable event backbone

- **Status:** Proposed
- **Decision owners:** Head of Data Platform and commerce domain leads
- **Review date:** 2026-12-06

## Context

Checkout requires five-minute freshness; orders require fifteen minutes and source-position
reconciliation. Current polling jobs skip positions after restart and lack deterministic replay.
Year-three combined peak is 7,128.649 records/second before retry/headroom. Restricted raw events
must remain in their approved region.

## Options considered

1. **Continue scheduled database polling.** Lowest immediate migration cost, but position gaps,
   source load, latency, and replay ownership remain weak.
2. **Direct producer-to-warehouse writes.** Low hop count, but couples producers to analytical
   availability/schema, weakens replay, and broadens credentials.
3. **Regional durable event backbone with contract-aware connectors.** Adds regional operations and
   cost, but provides ordered partitions, retention/replay, consumer isolation, and explicit lag.
4. **One global backbone.** Simpler global operations, but conflicts with Northstar's restricted raw
   residency policy and expands outage/blast radius.

## Decision

Use a managed, durable event backbone independently in each region for checkout and order changes.
Partition by stable business key to preserve per-entity order. Connectors record source positions;
consumers are idempotent and stop on unexplained gaps. Batch sources continue through manifest-based
landing rather than being forced into fake streaming.

## Consequences

Positive:

- deterministic replay and explicit consumer lag;
- operational sources do not depend on the analytical sink;
- regional isolation limits restricted-data movement and blast radius;
- multiple governed consumers can advance independently.

Negative/risk:

- at-least-once delivery requires idempotent sinks; “exactly once” is not claimed;
- regional logs, schemas, quotas, and on-call increase operational load;
- key skew can hot-spot partitions; re-keying is a migration;
- retention that is too short can make recovery impossible, while too long raises cost/privacy risk.

## Reversal trigger

Reopen this ADR if 95% of eligible sources remain daily batch after two quarters, sustained peak is
below 500 records/second, and the backbone exceeds 25% of platform run rate without a replay/SLO
benefit; or if a policy-approved cross-region service demonstrably meets regional isolation and a
regional exercise. Reversal requires preserving source-position and replay semantics during exit.
