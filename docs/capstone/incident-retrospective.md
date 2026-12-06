# Fictional incident retrospective: duplicated order revenue after replay

- **Incident:** NSC-DATA-2026-017 (fictional)
- **Severity:** SEV-1 data correctness
- **Duration:** 2h 42m consumer impact; 5h 18m to full reconciliation
- **Date:** 2026-08-14
- **Authors:** Orders, Finance Analytics, Data Platform, SRE
- **Status:** Actions accepted; no individual blame

## Executive summary

A connector deployment acknowledged source position 8,441,220 before the corresponding curated
transaction committed. The connector restarted from that position while a downstream transformation
used append-only writes without a stable event key. Approximately 2.1% of one region's order changes
were duplicated, inflating the hourly executive revenue dashboard by 1.7%. The finance close table
was protected by a separate daily reconciliation and was not published.

The freshness SLO stayed green, so the first automated signal was the 0.10% monetary-reconciliation
page 38 minutes after bad publication. The team rolled the dashboard alias back to the last good
version, rebuilt the affected position range, and reconciled every region/day before republishing.

## Impact

- 146 executive/product users saw inflated hourly revenue for 2h 42m.
- Two internal campaign decisions used the dashboard; both were reviewed and reversed without
  customer impact.
- No restricted data crossed a region and no external report was published.
- 11.4 million changes were replayed; emergency compute cost USD 3,840 (fictional).
- Orders freshness error budget was not consumed, exposing an SLI coverage gap; correctness spent
  one bad daily partition against its 30-day objective.

## Timeline (UTC)

| Time | Event |
| --- | --- |
| 09:02 | Connector version `orders-4.8.0` reaches 100% after canary. |
| 09:17 | Worker crashes after checkpoint acknowledgement and before curated commit. |
| 09:19 | Restart replays from position 8,441,220; append transformation duplicates rows. |
| 09:24 | Dashboard version publishes; freshness remains green. |
| 10:02 | Monetary reconciliation exceeds 0.10%; Finance Analytics is paged. |
| 10:10 | SEV-1 declared; dashboard marked unreliable. |
| 10:21 | Product alias rolled back to 08:55 last-known-good version. |
| 10:44 | Duplicate range and deployment correlation confirmed. |
| 11:07 | Connector rolled back; affected partition replay begins into isolated version. |
| 11:44 | Dashboard impact ends after corrected version passes smoke/reconciliation. |
| 14:20 | All descendants, caches, and regional aggregates reconcile; incident moves to monitoring. |

## Root cause and contributing factors

**Root cause:** checkpoint acknowledgement and target commit were not atomic or safely ordered, and
the target lacked an enforced stable event key. At-least-once redelivery therefore became duplicate
business rows.

Contributing factors:

- canary checked lag and throughput but not injected crash recovery;
- the dashboard SLO measured freshness/availability but not revenue correctness;
- deployment approval accepted an unowned waiver for the duplicate-key constraint;
- replay volume alert threshold was five times normal, while this replay peaked at 3.8×;
- runbook said “restart from checkpoint” without naming reconciliation evidence.

## What went well

- Daily finance publication was independently reconciled and remained blocked.
- Versioned product aliases enabled rollback in eleven minutes without deleting evidence.
- Source positions and lineage bounded the affected data/consumers quickly.
- Orders, Finance, Platform, and SRE established one IC and timeline.

## What went poorly

- Freshness appeared healthy throughout the correctness failure.
- The waiver had no expiry or accountable risk owner.
- Duplicate detection existed in a diagnostic query, not a blocking constraint.
- Campaign analysts learned through an ad hoc chat before the formal status update.

## Corrective actions

| Action | Owner | Due | Evidence |
| --- | --- | --- | --- |
| Commit target mutation and checkpoint atomically; otherwise advance checkpoint only after durable idempotent write | Platform ingestion | day 15 | crash-injection test at every transaction boundary |
| Enforce stable event/source-position uniqueness for order changes | Orders + Analytics Engineering | day 10 | changed duplicate blocks publication |
| Add correctness SLI to executive revenue product | Finance Analytics | day 7 | dashboard and page exercise |
| Add 1.5× replay/write-amplification warning and product budget guard | SRE | day 20 | replay exercise |
| Require owner/expiry for risk waivers; block expired waiver in CI | Governance | day 30 | policy test |
| Update replay runbook with bounded range and reconciliation | Platform on-call | day 5 | tabletop sign-off |
| Add consumer communication template and named liaison | Incident management | day 14 | next exercise observation |

## Lessons and follow-up validation

Fast data can be wrong data. Freshness, correctness, and availability need separate SLIs and owners.
At-least-once delivery is safe only when sink identity and checkpoint semantics are designed and
tested together. The incident closes after corrective actions pass a replay/crash exercise and
remain effective for 30 days—not when the dashboard first turns green.
