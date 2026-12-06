# Staged migration, cutover, rollback, and decommissioning

Migration proceeds product by product and region by region. “Dual run” means old and new paths read
the same bounded source interval and publish separately; consumers remain on the old alias until
the go/no-go authority signs the evidence. It does not mean uncontrolled double writes.

## Stages

| Stage | Work and evidence | Entry | Exit/go-no-go owner |
| --- | --- | --- | --- |
| 0. Baseline (days 0–15) | inventory sources/consumers/access; measure 30 days freshness, correctness, volume, cost; confirm contracts and regional policy | funded charter | Head of Data Platform + domain leads |
| 1. Foundation (days 10–30) | regional identity, landing, contracts/catalog, lineage, audit, cost tags, quarantine, restore automation | stage 0 source inventory ≥95% | Security + SRE sign controls/restore evidence |
| 2. Shadow ingestion (days 25–50) | connect checkout/orders in one non-EU region; no consumer traffic; reconcile positions/counts | contract fixtures pass | Source owner accepts position continuity |
| 3. Dual transformation (days 40–65) | new curated versions; 14 consecutive days reconciliation; performance/cost/load and privacy tests | shadow has zero unexplained gaps for 7 days | Product owner + Finance for orders |
| 4. Canary/cutover (days 60–80) | 5%, 25%, 50%, 100% read alias by consumer cohort; hold each step ≥1 business day | all cutover gates green | Change authority; rollback owner on call |
| 5. Observe/decommission (days 80–120) | 30-day observation; freeze old writes, archive evidence, revoke identities, delete by retention | 30 days SLO/quality green | System owner + security + governance |

EU restricted products begin only after the first region completes stage 4 and the privacy officer
approves regional evidence. Finance cutover never coincides with month/quarter close.

## Dual-run reconciliation

For identical source-position/time ranges, automation compares:

- source positions/manifests and missing/extra keys;
- total records by region/day/status;
- order amount/currency aggregates and refund/cancellation counts;
- deterministic sampled row hashes after approved normalization;
- freshness distributions and late-arrival behavior;
- deletion/tombstone completion and unauthorized-region count;
- consumer query results for a versioned fixture suite;
- unit cost and projected month-end run rate.

Differences are classified as expected contract change, expected late data, defect, or unexplained.
Only the first two may be waived, with named product-owner evidence and expiry.

## Measurable cutover gates

All gates must be green for 14 consecutive days unless the row states a longer window.

| Gate | Threshold | Evidence owner |
| --- | --- | --- |
| Position/partition completeness | zero unexplained gaps or missing partitions | Source owner |
| Record reconciliation | absolute difference ≤0.01% per region/day | Analytics engineering |
| Monetary reconciliation | absolute amount difference ≤0.05%; zero unapproved material difference | Finance Analytics |
| Freshness | ≥ product SLO and p95 no worse than old path by >10% | Product owner |
| Availability | query success ≥99.9%; canary error increase <0.1 percentage point | Serving on-call |
| Schema/consumer | 100% registered consumer fixture suites pass | Consumer owners |
| Security/access | 100% positive and negative policy tests; zero critical/high unresolved findings | Security |
| Privacy/region | zero restricted records outside allowed region; deletion exercise complete | Privacy officer |
| Recovery | two restores meet ingestion RPO/RTO; one regional exercise meets 60m/240m | SRE |
| Capacity | 1.5× provisioned peak for 60 min, backlog cleared within 30 min afterward | Platform performance owner |
| Cost | projected base ≤$220k/month and dual-run spend within $90k allocation | FinOps delegate |

A dashboard screenshot alone is not evidence; attach query/run identifiers, source range, artifact
revision, approver, and timestamp.

## Go/no-go meeting

Required: change authority (chair), product owner, source owner, platform lead, SRE, security,
privacy, Finance for monetary products, and consumer representative. Any security/privacy gate owner
may veto. The chair records `GO`, `NO-GO`, or `GO WITH TIME-BOUND WAIVER`; correctness, regional,
recovery, and critical security gates cannot be waived.

## Rollback

| Trigger | Immediate action | Decision owner | Execution owner |
| --- | --- | --- | --- |
| Position gap, missing partition, >0.05% monetary difference | stop canary; restore old read alias | Product owner / Finance | Analytics serving on-call |
| Freshness/availability page during hold | return previous cohort to old alias | Incident commander | Serving on-call |
| Restricted cross-region record or access bypass | stop export, revoke identity, invoke privacy runbook | Security IC + privacy officer | Platform security |
| Regional recovery exceeds RTO | serve approved last-known-good aggregates; halt expansion | SRE lead | Regional platform on-call |
| Forecast >$260k without approval | halt new cohorts/non-production burst | Head of Data Platform | FinOps + platform |

The old path remains read-only-ready through the 30-day observation window. Rollback switches the
consumer alias and stops new-path publication; it does not reverse source commits. New-path data is
preserved for evidence, then replayed/corrected in a new version. The rollback owner is on call for
every canary step and has pre-tested permissions.

## Decommission checklist

After 30 stable days and formal product-owner acceptance:

1. Export final reconciliation, lineage, access, restore, cost, and decision evidence.
2. Stop old schedules/connectors; monitor for calls for seven days before removing endpoints.
3. Revoke service identities, secrets, firewall rules, egress paths, and operator groups.
4. Remove old consumer aliases and update catalog/runbooks/on-call ownership.
5. Delete data according to classification retention; do not extend restricted retention merely for
   migration convenience. Record deletion proof.
6. Release temporary dual-run capacity and confirm the next forecast excludes it.
7. Close only after an orphan-resource scan and architecture-council review.

If any consumer cannot migrate, it becomes a separately funded exception with an owner and expiry;
it does not silently keep the entire legacy platform alive.
