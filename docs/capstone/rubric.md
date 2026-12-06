# Capstone scoring rubric

Score each criterion 0 (weak), 2 (adequate), or 4 (strong). Scores 1 and 3 may be used only when the
evidence genuinely falls between anchors; the evaluator must explain why. Maximum: 40.

| Criterion | Weak — 0 | Adequate — 2 | Strong — 4 |
| --- | --- | --- | --- |
| Requirements and assumptions | Generic company; missing units/owners; contradictory numbers | Volumes, latency, regions, budget, team stated | Central editable assumptions; formulas verify totals; sensitivities challenge design |
| Architecture and trade-offs | Boxes/tools without flows or alternatives | Context/container views and main components explained | Trust boundaries, critical flows, failure/cost/team consequences and accessible text alternatives |
| Contracts, lineage, quality | “Use schema registry/tests” only | Keys, versions, owners, basic gates | Semantic compatibility, delete/order rules, lineage impact, blocking thresholds, quarantine lifecycle |
| Security, privacy, retention | Encryption/RBAC slogans | Classes, least privilege, retention, audit named | Regional/purpose controls, key/identity lifecycle, deletion proof, incident/legal ownership, negative tests |
| SLOs and operations | Metrics without consumer promise or owner | Freshness/availability objectives and runbooks | Distinct freshness/correctness/availability SLIs, error-budget alerts, actionable ownership, exercises |
| Capacity and cost | Unsupported scale or vendor-price total | Formula, base capacity, monthly estimate | Source/workload derivation, headroom, unit costs, sensitivity, budget decision rules and uncertainty |
| ADR quality | Tool preference presented as fact | Three ADRs with context/options/decision | Meaningful alternatives, positive/negative consequences, owners, measurable reversal triggers |
| Migration and rollback | Big-bang timeline; “rollback if needed” | Phases, dual run, basic gates | 14-day reconciliation, cohort canary, non-waivable gates, trigger/decision/execution owners, decommission proof |
| Failure and incident learning | Happy path only or blame | Required failure modes and retrospective present | Independent detection, bounded replay, compliant outage/privacy response, root cause and owned corrective evidence |
| Delivery leadership | Unowned task list | 90-day milestones and teams | Capacity math, protected operational reserve, accountable decisions, budget release, explicit scope/no-go choices |

## Score interpretation

- **34–40: strong senior/lead evidence.** Internally coherent, operationally owned, reversible, and
  candid about uncertainty. This is not automatic production approval.
- **25–33: adequate with material review items.** Direction is credible, but at least one operating,
  migration, security, or cost dimension needs stronger evidence before approval.
- **15–24: weak architecture proposal.** Important content exists but decisions are not safely
  testable or owned.
- **0–14: incomplete.** Mostly diagrams/tool names or missing required deliverables.

## Critical caps

Regardless of arithmetic score:

- no measurable rollback/cutover ownership caps the result at 24;
- no concrete security/privacy/regional controls caps it at 24;
- contradictory or unexplained capacity/cost assumptions cap it at 24;
- no correctness SLO for monetary data caps it at 24;
- no diagram text alternative or non-rendering diagram caps architecture criterion at 0;
- fabricated vendor performance/cost claims or implication of production certification require
  revision before scoring.

## Evaluator evidence checklist

Record links or section names for every score. Run the assumptions verifier, inspect both diagram
text alternatives, trace one order from source to consumer/deletion, simulate one rollback decision,
and ask the learner to defend one ADR reversal. A polished document without these demonstrations is
not strong evidence.
