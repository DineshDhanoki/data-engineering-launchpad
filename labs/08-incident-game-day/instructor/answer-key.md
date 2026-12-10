# Instructor answer key

This is one evidence-supported interpretation, not a script learners must repeat.

## Facts available from evidence

- `run-20260107-0942` completed with process exit code `0` and checkpoint
  `source-position-0006`.
- Schema, row-count, and freshness checks passed.
- Revenue reconciliation failed for `2026-01-05`.
- The observed partition reports 2 paid orders and 7,500 cents; current-state reconciliation
  expects 1 paid order and 5,000 cents.
- `revenue-2.0.0` changed the publication source to event history shortly before the run.
- `inc-101` has a historical paid version followed by a current refunded version.
- One fictional finance dashboard reported the symptom; evidence does not prove it is the only
  downstream consumer.

## Diagnosis

The defective publication aggregates every historical `paid` row from `bronze_orders`. It counts
`inc-101` even though its latest `silver_orders` state is `refunded`. The correct Lab 01 contract
aggregates only current paid silver rows.

This is why process success, valid schemas, row counts, freshness, and checkpoint progress all stay
green while the business result is wrong.

## Assumptions requiring confirmation

- The committed synthetic input is the trusted source for replay.
- The named dashboard is the only affected consumer.
- No cached or exported descendants exist outside the workspace.
- The previous deployment remains compatible with the current schema.

The local exercise intentionally makes these safe enough to continue. A production response would
need lineage, ownership, retention, and deployment evidence before declaring impact complete.

## Defensible decisions

Containment should disable publication without deleting the database or evidence. Either recovery
is acceptable:

- **Rollback/replay:** restore `revenue-1.0.0`, replay the trusted input, reconcile, then re-enable
  publication. This is simplest for the bounded fixture.
- **Forward repair:** replace only `2026-01-05` using current paid silver rows and deploy
  `revenue-2.0.1`. This demonstrates bounded repair but needs stronger impact evidence in reality.

Both implementations commit containment and repair as separate idempotent boundaries. Retrying
after either injected interruption reaches the same baseline and checkpoint.

## Hindsight—not facts available at declaration

- The paid-then-refunded fixture should have blocked the deployment.
- A successful process exit should never have been treated as publication correctness.
- Freshness, availability, and correctness need separate controls and owners.
- The change description was technically accurate but did not explain the semantic risk of using
  event history rather than current state.

Do not rewrite these observations as if responders knew the root cause at 10:02.

## Follow-up quality

“Be more careful,” “monitor better,” and “communicate more” are not verifiable actions. Useful
actions identify a concrete prevention/detection/containment/recovery change, an owner role, a due
date, and observable evidence. The reference JSON gives examples across all four categories.
