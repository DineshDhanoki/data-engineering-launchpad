# Lab 08: executable data-incident recovery game day

This local exercise creates a **fictional** revenue incident. The pipeline process exits
successfully, freshness remains healthy, and tables have valid schemas—but one published revenue
partition is wrong. Diagnose it from evidence, contain publication, choose a recovery strategy,
verify the final state, communicate clearly, and propose actions that can be tested.

Do not read the [`instructor`](instructor/) directory before attempting the exercise if you want
the diagnostic experience. Nothing in this lab uses real customer data, credentials, network
services, wall-clock waiting, or psychological-pressure simulation.

## Learner level and prerequisites

This is a senior/lead exercise with a practical path for platform engineers. First complete:

- [Lab 01](../01-orders/README.md), including idempotent replay;
- the [reconciliation runbook](../../docs/reconciliation-runbook.md); and
- the [architecture capstone incident material](../../docs/capstone/incident-retrospective.md).

You should understand current-state modeling, backfills, data-quality evidence, ownership, and
rollback. Python 3.11–3.14 and SQLite are sufficient.

## Learning objectives

By the end, you should be able to:

1. separate process success, freshness, and schema validity from business correctness;
2. establish the affected data window and records from incomplete evidence;
3. record facts separately from assumptions, decisions, and hindsight;
4. contain publication without deleting evidence;
5. compare rollback/replay with forward repair;
6. recover safely after an interrupted step and prove the final state; and
7. turn follow-up actions into owned, testable prevention/detection/containment/recovery work.

## Prepare the disposable scenario

From the repository root:

```bash
python3 -m launchpad.incident_game_day prepare \
  --workspace generated/incident-game-day
```

Use `python` instead of `python3` on Windows. Expected summary:

```json
{
  "evidence_files": 6,
  "pipeline_exit_code": 0,
  "pipeline_status": "completed",
  "reconciliation_status": "fail",
  "status": "incident_ready",
  "workspace": "generated/incident-game-day"
}
```

The command refuses a nonempty workspace, so it will not overwrite an earlier attempt.

## Investigate before recovering

Start with `evidence/run-metadata.json`, `quality-results.json`, and `pipeline.log`. Then decide
which additional evidence you need. The workspace contains:

| Evidence | What it can establish | What it cannot establish alone |
| --- | --- | --- |
| `run-metadata.json` | process status, deployment, checkpoint, counts | business correctness |
| `quality-results.json` | which control failed | affected records or root cause |
| `reconciliation.json` | mismatched partition and expected/actual values | why the mismatch occurred |
| `change-record.json` | nearby deployment and rollback availability | proof that the change caused impact |
| `consumer-report.json` | one named fictional consumer symptom | complete lineage or consumer impact |
| `pipeline.log` | bounded event sequence | row contents or a definitive diagnosis |

The SQLite database is deliberately inspectable. Use Python's `sqlite3` module or another local
SQLite reader. Do not edit it while investigating. Questions to answer:

- What facts prove the pipeline completed?
- Which evidence proves the publication is wrong?
- What is the affected date and which order history explains the difference?
- What should be contained before repair?
- Which assumptions still need confirmation?
- Which recovery strategy has the safer trade-off in this scenario?

Copy [`templates/learner-response.json`](templates/learner-response.json) into your generated
workspace and fill it using **role names**, not personal names or contact information. It covers
incident command, severity rationale, affected window, timeline, ownership, containment,
stakeholder communication, recovery, verification evidence, and retrospective actions.

## Choose and rehearse a recovery

Both strategies are supported and must converge on the same reconciled revenue:

- `rollback-replay` restores the previous publication rule and replays the trusted input. It is
  easier to reason about here, but a real rollback can be unavailable or incompatible.
- `forward-repair` patches only the affected partition and advances the deployment version. It can
  reduce recomputation, but it demands a precisely bounded impact analysis and leaves more room for
  missed descendants.

To rehearse interruption after containment:

```bash
python3 -m launchpad.incident_game_day recover \
  --workspace generated/incident-game-day \
  --strategy rollback-replay \
  --fail-after containment
```

The intentional command failure occurs **after** containment is committed. Rerun without
`--fail-after`; completed steps are idempotent:

```bash
python3 -m launchpad.incident_game_day recover \
  --workspace generated/incident-game-day \
  --strategy rollback-replay
```

Use a new workspace to compare `forward-repair`; one workspace cannot mix strategies. You can also
inject failure after `repair`.

## Verify recovery and review the response

```bash
python3 -m launchpad.incident_game_day verify \
  --workspace generated/incident-game-day

python3 -m launchpad.incident_game_day review-response \
  --response generated/incident-game-day/learner-response.json
```

The recovery validator checks fresh silver-to-gold reconciliation, the approved baseline, logical
duplicate prevention, current-order uniqueness, checkpoint state, containment release, and all
recovery steps. A second recovery run must return the same passing result.

The response review requires facts, assumptions, decisions, hindsight, verification evidence, and
owned actions. It deliberately rejects vague actions such as “be more careful” because they do not
name a change or evidence.

## Reset and teardown

Every artifact is under the workspace you chose. To reset, create a differently named workspace.
After preserving any response you want to keep, delete only the generated exercise directory:

```bash
rm -r generated/incident-game-day
```

PowerShell equivalent:

```powershell
Remove-Item -Recurse generated/incident-game-day
```

Never point teardown at a real pipeline database or a broad parent directory.

## Facilitation and accessibility

See the [facilitator guide](instructor/facilitator-guide.md) for a 60–90 minute, no-surprise format.
The exercise has no countdown, flashing UI, sound, or color-only signal. Evidence and expected
results are text/JSON, tables have headers, and participants may work asynchronously or use assistive
technology. Evaluate reasoning and evidence—not typing speed, assertiveness, or one preferred
communication style.

## Production limitations

This deterministic SQLite exercise does not reproduce distributed transactions, real paging,
organizational authority, production scale, ambiguous ownership, or the stress and coordination
cost of a real incident. Passing it proves only that the learner completed this bounded scenario.
The provided severity and roles are examples, not universal incident policy.

## Primary references

Reviewed 2026-12-10:

- [Google SRE Workbook: Incident Response](https://sre.google/workbook/incident-response/)
- [Google SRE: Postmortem Culture—Learning from Failure](https://sre.google/sre-book/postmortem-culture/)
- [NIST SP 800-61 Rev. 3](https://csrc.nist.gov/pubs/sp/800/61/r3/final), used only as general
  response/recovery context; this lab is a data-correctness exercise, not cybersecurity compliance
  training.
