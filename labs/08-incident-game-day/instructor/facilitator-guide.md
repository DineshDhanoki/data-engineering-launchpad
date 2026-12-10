# Facilitator guide

## Purpose and boundaries

This is a collaborative evidence-and-recovery exercise, not a stress test or personality
assessment. Tell participants in advance that the incident is synthetic, no individual is being
evaluated, no production system is involved, and they may pause or use assistive technology.

Recommended duration: 60–90 minutes.

## Suggested flow

| Time | Activity | Facilitator role |
| --- | --- | --- |
| 0–10 min | Prepare scenario; name incident-command and owner roles | Confirm boundaries and objectives |
| 10–30 min | Review initial evidence; list facts and assumptions | Ask what evidence supports each claim |
| 30–45 min | Bound impact and choose containment | Do not reveal the defective query |
| 45–60 min | Compare recovery strategies; inject one interruption | Require a verification plan before recovery |
| 60–75 min | Recover and run the validator | Ask why process success was insufficient |
| 75–90 min | Stakeholder update and retrospective actions | Reject blame and vague follow-ups |

There is no penalty for taking longer. For asynchronous use, provide the same artifacts and accept a
written response.

## Progressive hints

Offer hints only when requested:

1. Compare `run-metadata.json` with `reconciliation.json`; they describe different success signals.
2. Compare the change record's publication source with the bronze/silver table meanings from Lab 01.
3. Inspect the history and current state for orders on the mismatched date.
4. Ask whether a historical `paid` event should remain revenue after a later `refunded` event.

## Evidence-based review rubric

A strong response:

- labels facts, assumptions, decisions, and hindsight separately;
- bounds impact without claiming unknown consumers are safe;
- contains publication before modifying evidence;
- explains the rollback/replay and forward-repair trade-off;
- survives an injected interruption and reruns idempotently;
- verifies business reconciliation, duplicate prevention, and checkpoint state; and
- assigns specific follow-up work to roles with dates and machine-observable evidence.

Do not grade confidence, speaking speed, job title, or exact phrasing. Multiple severity and recovery
choices can be defensible when supported by the evidence.

## Instructor materials

- [`answer-key.md`](answer-key.md) separates known facts, likely diagnosis, decisions, and hindsight.
- [`reference-response.json`](reference-response.json) passes the machine response review and is one
  example, not the only acceptable response.

Do not copy instructor materials into the generated learner evidence directory.
