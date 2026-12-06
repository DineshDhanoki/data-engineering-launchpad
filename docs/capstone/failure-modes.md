# Failure-mode analysis

Risk ratings are scenario priorities, not universal probabilities. Each response preserves source
truth and creates a new version instead of editing published history in place.

| Mode | Detection | Immediate containment | Recovery and proof | Owner | Objective |
| --- | --- | --- | --- | --- | --- |
| Late data | event-time lag, missing manifest, watermark distribution | mark product stale; hold incomplete partition; keep last-known-good | replay ordinary idempotent path; reconcile position/count/value; republish version | Source owner + ingestion | product freshness SLO |
| Duplicate/replay storm | duplicate-key rate, checkpoint regression, backlog, write amplification | pause affected consumer partition; rate-limit replay; preserve log | restore last good checkpoint, replay bounded range, prove stable keys and unchanged aggregates | Platform ingestion | RPO 15m, RTO 120m |
| Regional outage | regional health, log/landing failures, consumer error budget | declare region; freeze policy; route only approved aggregates | restore metadata/curated, replay regional source, reconcile, controlled failback | SRE IC | RPO 60m, RTO 240m |
| Breaking schema/semantic change | unknown major version, parse/null spike, classification diff, consumer fixtures | quarantine new version; retain prior product | producer corrects or versions contract; dual-read tests; lineage impact and backfill | Producer owner | no silent coercion |
| Privacy/security incident | DLP/policy failure, anomalous export, audit alert, consumer report | revoke identity/export; isolate evidence; page privacy/security within 30m | scope via lineage/audit, approved deletion/key rotation, policy retest, notification by counsel | Security IC + privacy officer | containment ≤30m |

## Late and out-of-order data

The platform distinguishes source event time, source order, ingest time, and processing time. A
bounded late window may update an unpublished partition; after publication, correction creates a
new version and consumer notice. Events beyond the product's documented window are not discarded:
they enter a correction queue with source/product owners. Finance never closes on an incomplete
partition merely because a watermark advanced.

Worst case: a regional checkout connector is healthy but the source clock is wrong, making fresh
events appear late. Mitigation compares source positions and ingest time before declaring loss.
Recovery corrects the producer clock mapping, replays the affected positions, reconciles, and
records which consumer decisions saw the wrong event-time window.

## Replay and duplicate delivery

Consumers use stable event/source keys, conditional writes, and durable checkpoints. An exact
duplicate is a no-op; a repeated key with a changed payload is a conflict and stops that partition.
Checkpoint advancement cannot precede the durable sink transaction. A replay request names source,
region, start/end position, reason, expected volume, owner, expiry, and downstream products.

Worst case: an operator resets a checkpoint by seven days while autoscaling masks the backlog.
Write amplification threatens serving and cost. The system pauses the consumer, verifies the last
good checkpoint, uses ledger evidence to bound duplicate/no-op behavior, and replays in throttled
segments with aggregate comparisons. It does not delete the ledger to make the replay “clean.”

## Regional outage

The global control plane may continue to show metadata, but restricted raw/curated processing stays
in-region. Approved aggregates can fail over with a visible freshness watermark. If compliant
regional recovery capacity is unavailable, restricted products remain unavailable rather than
moving silently. Restore order is identity/keys, metadata/checkpoints, curated snapshots, then
landing/log replay. Failback occurs only after reconciliation and 24 stable hours.

Dependency risk: identity, key management, DNS, and observability may share a hidden regional
dependency. Quarterly restores and the annual regional exercise must disable the region rather than
only stop an application process.

## Schema break

Syntactic compatibility is insufficient: a field can retain its type while currency units or status
meaning changes. Contracts include semantic description, classification, allowed values, owner, and
examples. Runtime accepts only known major versions. Emergency permissive parsing is prohibited for
restricted and monetary products. Recovery uses a producer-supplied correction or new contract,
consumer fixtures, backfill into a new product version, and explicit alias promotion.

## Privacy incident

Example: support free text reaches a shared aggregate because redaction was disabled in one region.
Containment stops export, revokes the workload identity, and preserves audit evidence. Lineage finds
each object, table, cache, report, and recipient. Privacy/legal determine notification and holds.
Engineering performs approved deletion/rotation, verifies no unauthorized copies remain, tests the
fixed policy negatively and positively, and documents affected time/subjects/regions. “Delete logs”
is never an initial containment step because it destroys evidence.

## Failure-analysis review questions

- Is detection independent of the component that failed?
- Does recovery start from a named last-known-good position/version?
- Can the response violate regional, privacy, or financial controls under pressure?
- Who may trade correctness for availability, and for which product?
- What is the maximum unbounded queue/storage/cost growth?
- Which exercise proves the RTO/RPO rather than merely documenting it?

Detailed procedures are in [runbooks.md](runbooks.md).
