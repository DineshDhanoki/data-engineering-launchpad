# Ninety-day delivery plan

The plan establishes one production canary and evidence for broader migration; it does not promise
to migrate every region/product in 90 days. Thirteen weeks of nominal capacity are available.

## Capacity allocation

Platform and analytics engineering reserve 20% for operations and existing commitments.

| Group | Nominal person-weeks | Capstone allocation | Planned use |
| --- | ---: | ---: | --- |
| Data Platform (6) | 78 | 62 | foundation 16; ingestion 18; migration 12; observability 8; recovery 8 |
| Analytics Engineering (5) | 65 | 52 | contracts/models 34; reconciliation 10; consumer migration 8 |
| Shared SRE (1.0 FTE) | 13 | 13 | SLO/alerts 4; restore/outage exercises 6; release safety 3 |
| Shared Security (0.5 FTE) | 6.5 | 6.5 | identity/policy 3; threat/access review 2; incident exercise 1.5 |
| Governance (1.0 FTE) | 13 | 13 | catalog/classification 5; retention/deletion 4; stewardship/waivers 4 |
| Four domain stewards (0.25 each) | 13 | 13 | semantics/contracts 6; reconciliation 4; cutover acceptance 3 |

If operational demand consumes the reserve, scope reduces before controls or tests do. The program
does not treat shared SRE/security as full-time hidden capacity.

## Days 0–30: baseline and safe foundation

Outcomes:

- charter, product/source/consumer inventory, RACI, budget and risk register approved;
- 30-day baseline capture started for volume, freshness, correctness, availability, cost;
- checkout/order contract v1 with classification, owner, keys, compatibility, synthetic fixtures;
- regional identity/key/landing prototype with audit and mandatory cost tags;
- metadata catalog and lineage proof for one synthetic flow;
- reconciliation definitions agreed with Finance and product owners;
- restore automation demonstrates a non-production metadata restore;
- ADRs accepted or amended by named owners.

Day-30 exit criteria: ≥95% in-scope sources/consumers owned; no unresolved critical threat-model
finding; assumptions verifier passes; source fixtures block one breaking schema and changed duplicate;
monthly forecast remains within one-time/run-rate bounds.

## Days 31–60: shadow and dual run

Outcomes:

- checkout and order connectors shadow one non-EU region with position continuity;
- landing/curated quality gates, quarantine expiry, lineage, and access policies active;
- new versions of checkout/order curated products run without consumer traffic;
- dual-run dashboard reports counts, amounts, missing/extra keys, positions, freshness, and cost;
- failure injection covers target-before-checkpoint crash, replay storm, late event, schema break;
- first restore meets RPO/RTO; privacy deletion trace reaches all registered descendants;
- incident and consumer communication tabletop completed.

Day-60 exit criteria: seven days zero unexplained gaps; reconciliation thresholds green; restricted
data test proves no unauthorized regional export; owner/runbook present for every page; no expired
waiver; dual-run spend within allocation.

## Days 61–90: canary, recovery evidence, and scale decision

Outcomes:

- complete 14 consecutive green dual-run days;
- two restores and one controlled regional outage meet targets;
- 1.5× provisioned-peak test runs 60 minutes and clears backlog within 30 minutes;
- one low-risk product moves through 5%, 25%, 50%, and 100% consumer cohorts;
- Finance order product reaches go/no-go but avoids close-period cutover;
- security/privacy/consumer evidence pack and rollback exercise accepted;
- year-three base/sensitivity forecast reviewed; temporary capacity has expiry;
- days 91–120 regional/product rollout or redesign decision funded.

Day-90 success is a reversible, observable production canary plus credible evidence—not number of
components deployed. A no-go with documented failed assumptions can be a stronger outcome than an
unsafe cutover.

## Milestones and accountable decisions

| Day | Milestone | Accountable decision |
| ---: | --- | --- |
| 10 | Contracts and inventory | Domain leads accept source semantics/owners |
| 20 | Threat/cost/ADR review | Architecture council accepts or changes design |
| 30 | Foundation exit | Security/SRE allow shadow data |
| 45 | Shadow checkpoint | Source owners accept position continuity |
| 60 | Dual-run exit | Product owners allow 14-day gate window |
| 75 | Recovery/capacity evidence | SRE/security accept canary readiness |
| 80–88 | Cohort canary | Change authority advances or rolls back each step |
| 90 | Scale/no-go review | Executive sponsor funds rollout, remediation, or reversal |

## One-time budget controls

The USD 750,000 allocation in [capacity-cost.md](capacity-cost.md) is released by milestone, not
pre-spent. Temporary dual-run resources carry day-120 expiry. Contingency requires architecture
council approval and cannot mask permanent run-rate above USD 260,000. Procurement commitments that
outlive rollback wait until the day-90 decision.

## Principal delivery risks

| Risk | Early signal | Response/owner |
| --- | --- | --- |
| Domain stewards unavailable | contract decisions >3 business days | reduce source scope; executive sponsor resolves ownership |
| Hidden consumers | legacy query activity absent from catalog | access-log discovery; preserve read-only alias with expiry |
| Reconciliation disagreement | Finance/product use different definitions | decision record owned by Finance; no monetary cutover |
| Platform team overloaded | reserve consumed two sprints | stop parallel region; protect operations/recovery work |
| Vendor/procurement delay | foundation contract misses day 20 | use reversible local proof; do not bypass security review |
| Cost exceeds forecast | weekly forecast >$220k | invoke spend runbook; reduce non-production/scan waste |
