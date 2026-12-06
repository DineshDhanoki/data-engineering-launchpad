# Senior data-platform architecture capstone

This capstone asks a senior/lead learner to design and defend a migration for **Northstar Cart**, a
fictional multi-region commerce marketplace. Every company, person, dataset, incident, price, and
constraint is synthetic. The supplied design is one evidence-backed reference submission—not a
canonical architecture or production certification.

## Prerequisites and evaluation goal

Review the reliable-pipeline and platform-engineering roadmap sections first. A strong submission
must connect business requirements to capacity, security, operations, migration safety, and team
ownership. A diagram without measurable decisions is insufficient.

The evaluator should be able to answer:

1. What fails, who is paged, and how service is restored?
2. Which data can cross a regional or trust boundary, and why?
3. Which assumptions drive cost and capacity, and what happens when they change?
4. What evidence permits cutover, and who can order rollback?
5. Which decision would be reversed first if the scenario changes?

## Scenario

Northstar Cart has 1,800 employees and four commerce domain teams across `eu-west`, `us-east`, and
`ap-south`. The current platform consists of regional operational databases, ad hoc change-data
capture jobs, object-storage extracts, and one central analytics warehouse. It serves executive
dashboards, product analytics, finance reporting, customer support, and data-science features.

Current source load is 54 million records and 69.4 decimal GB per day. At the three-year planning
horizon, source-specific growth produces 165.276 million records and 210.088 GB per day, with a
combined modeled peak of 7,128.649 records/second. Consumer workloads scan 17.6 TB/day. These
numbers and every formula live in [`assumptions.json`](assumptions.json), not in hidden spreadsheets.

Current failure modes:

- polling jobs silently skip log positions after restarts;
- late files overwrite newer partitions without deterministic replay;
- breaking source columns reach dashboards before owners are notified;
- one central identity grants broad warehouse access without purpose or region constraints;
- freshness alerts page the platform team without naming the producing or consuming owner;
- regional recovery is documented but has not been exercised;
- monthly spend is visible after invoice close, too late for corrective action.

Regional policy constraints are deliberately stricter than a legal minimum: restricted EU source
rows remain in the EU raw/curated zone; payment credentials never enter analytics and only tokenized
references are accepted; cross-region replication is limited to approved pseudonymous or aggregate
products. Legal and privacy counsel remain accountable for real regulatory interpretation.

## Business and operational objectives

- Checkout-derived data: five-minute freshness requirement.
- Orders: fifteen-minute freshness and monetary reconciliation.
- Catalog: six-hour freshness; support exports: daily freshness.
- Stream ingestion recovery: RPO 15 minutes, RTO 120 minutes.
- Regional analytics recovery: RPO 60 minutes, RTO 240 minutes.
- Privacy containment begins within 30 minutes of confirmed exposure.
- Base monthly platform budget: USD 180,000–260,000; one-time migration budget: USD 750,000.
- Available team: six platform engineers, five analytics engineers, one shared SRE FTE, 0.5 shared
  security FTE, one governance FTE, and 0.25 domain-steward FTE from each commerce team.

## Deliverable map

| Evidence | Reference submission |
| --- | --- |
| Context/container diagrams, flows, trust boundaries | [Architecture](architecture.md) |
| Contracts, ownership, lineage, quality, access, SLOs | [Governance and operations](governance-operations.md) |
| Capacity, costs, formulas, sensitivity | [Capacity and cost](capacity-cost.md) |
| Meaningful alternatives and reversal criteria | [ADRs](adrs/README.md) |
| Dual-run, go/no-go, rollback, decommissioning | [Migration plan](migration.md) |
| Late data, replay, outage, schema, privacy | [Failure modes](failure-modes.md) and [runbooks](runbooks.md) |
| Incident learning | [Incident retrospective](incident-retrospective.md) |
| Sequenced ownership | [90-day delivery plan](delivery-plan.md) |
| Weak/adequate/strong evidence | [Scoring rubric](rubric.md) |
| Dated primary sources | [References](references.md) |

## Verify the numerical model

From the repository root:

```bash
python3 -m launchpad.capstone --assumptions docs/capstone/assumptions.json
python3 -m unittest tests.test_capstone -v
python3 -m launchpad.preflight
```

The first command recalculates source growth, throughput, retention capacity, workload scans, cost
lines, contingency, and sensitivity scenarios. It exits non-zero if a documented expected total no
longer matches the assumptions or if the base case leaves the approved budget range.

## Submission instructions

Use the reference as a reviewable example, then change at least two material assumptions and defend
the consequences. A submission must include all artifacts in the deliverable map, name an owner for
every control and rollback, preserve accessible text alternatives for diagrams, and cite primary
sources with a review date. Score it with [`rubric.md`](rubric.md); passing CI alone is not evidence
that the architecture is safe, affordable, or appropriate for another organization.
