# Lab 07: local dbt models and data tests

This optional lab uses synthetic order versions to teach dbt model boundaries, keys, grain,
lineage, schema tests, and business reconciliation. It runs entirely against a local DuckDB file;
it needs no account, credential, cloud service, or change to Lab 01.

Complete Lab 01 first. You should understand SQL grouping and window functions, the difference
between an event row and current entity state, and why integer cents are safer than floating-point
currency for exact reconciliation.

## Learning objectives

After the lab you should be able to:

- explain the grain and ownership boundary of a staging model and two marts;
- distinguish `not_null`, `unique`, `accepted_values`, and relationship tests from a business-rule
  reconciliation test;
- reproduce a defect that passes schema tests but overstates revenue;
- use dbt artifacts and documentation to inspect dependencies and test evidence;
- recover deterministically without editing the canonical fixture;
- explain why this local exercise is not a production dbt deployment.

## Supported toolchain and setup

Use Python 3.12 or 3.13. The exact direct dependencies are declared in `requirements-dbt.in`; the
fully resolved `requirements-dbt.lock` is the reproducible installation input. Python 3.14 is not
claimed even though dbt lists support: the reviewed v1 stack currently emits a Pydantic v1
compatibility warning there.

This is intentionally isolated because the lock currently resolves 61 packages. One transitive
component (`dbt-core-experimental-parser`) is distributed as source and builds a platform wheel
during installation, so the hash-checked lock is reproducible at the resolved-package level but is
not a hermetic or offline software-supply-chain guarantee. Do not install it into the repository's
standard-library environment.

From the repository root on macOS/Linux:

```bash
python3.13 -m venv .venv-dbt
source .venv-dbt/bin/activate
python -m pip install --require-hashes -r labs/07-dbt/requirements-dbt.lock
python labs/07-dbt/verify_lab.py
```

On Windows PowerShell, create the environment with `py -3.13 -m venv .venv-dbt`, activate with
`.venv-dbt\Scripts\Activate.ps1`, and run the same two `python` commands. CI runs the verifier on
Ubuntu with Python 3.13. The verifier uses temporary databases and removes them automatically.

The expected machine-readable summary is:

```json
{
  "canonical": {"current_orders": 6, "paid_revenue_cents": 6500},
  "docs": "generated",
  "intentional_failure": "assert_daily_revenue_reconciles",
  "recovery": "pass",
  "status": "pass",
  "workspace_removed": true
}
```

## Model and test boundaries

| Node | Grain | Purpose |
| --- | --- | --- |
| `orders_valid` / `orders_invalid` | one source version per `order_id`, `version` | explicit synthetic fixtures |
| `stg_orders` | one typed source version per `order_id`, `version` | source boundary and normalization |
| `current_orders` | one latest row per `order_id` | deterministic current-state mart |
| `daily_revenue` | one row per UTC revenue date | paid current-order aggregate |
| `expected_daily_revenue` | one approved row per date | independent control totals |

Schema tests prove keys are populated/unique where declared, statuses are accepted, and customer
keys resolve. The singular `assert_daily_revenue_reconciles` test performs a full outer comparison
with the approved control totals. The invalid fixture adds a new, otherwise valid order that reuses
payment reference `p104`; model keys and relationships still pass, but January 3 revenue is counted
twice and the business test fails. That is the intended lesson: green schema tests do not prove a
metric is correct.

## Run each path manually

Prepare the fixed, ignored workspace and point the profile to its local database:

```bash
python labs/07-dbt/workspace.py prepare
export DBT_DUCKDB_PATH="$PWD/labs/07-dbt/generated/orders.duckdb"
```

On Windows PowerShell, set the equivalent path with:

```powershell
$env:DBT_DUCKDB_PATH = "$PWD\labs\07-dbt\generated\orders.duckdb"
```

Build the canonical path:

```bash
dbt build --project-dir labs/07-dbt --profiles-dir labs/07-dbt \
  --target valid --vars '{"orders_fixture":"orders_valid"}'
```

The build must report every model/seed/schema test and `assert_daily_revenue_reconciles` as passing.
To inspect lineage artifacts:

```bash
dbt docs generate --project-dir labs/07-dbt --profiles-dir labs/07-dbt --target valid
dbt docs serve --project-dir labs/07-dbt --profiles-dir labs/07-dbt --port 8080
```

Stop the local documentation server with `Ctrl-C`. It binds a local port; do not expose it as a
public service.

Reproduce the deliberate defect in the same local database:

```bash
dbt build --project-dir labs/07-dbt --profiles-dir labs/07-dbt \
  --target failure --vars '{"orders_fixture":"orders_invalid"}'
```

The command must exit non-zero only because `assert_daily_revenue_reconciles` returns the January 3
difference. If a schema test also fails, the exercise no longer proves the intended boundary.

Recover without changing a fixture:

```bash
dbt build --full-refresh --project-dir labs/07-dbt --profiles-dir labs/07-dbt \
  --target valid --vars '{"orders_fixture":"orders_valid"}'
```

Then remove dbt's generated logs/artifacts and the local database. The workspace cleanup is
idempotent and refuses a directory without the lab's exact marker:

```bash
dbt clean --project-dir labs/07-dbt --profiles-dir labs/07-dbt
python labs/07-dbt/workspace.py clean
```

## Maintenance policy and limitations

Review the input and resolved lock every 90 days. An upgrade must rerun the canonical,
failure, recovery, artifact, cleanup, full-unit, and preflight checks. Reconsider dbt v2 after its
DuckDB adapter leaves Beta and its documented feature-parity/static-analysis gaps no longer affect
this fixture-based lab.

This is not production orchestration or warehouse evidence. It does not teach incremental models,
snapshots, permissions, semantic models, concurrency, deployment, dbt Cloud, cost, or incident
response. DuckDB is single-process local analytics; its success says nothing about a distributed
warehouse. The control total is deliberately tiny and known in advance. In production, control
totals need independent ownership and a defined response when the source of truth is itself wrong.

Primary references reviewed 2026-12-07:

- [dbt data tests](https://docs.getdbt.com/docs/build/data-tests)
- [dbt project best practices](https://docs.getdbt.com/best-practices)
- [dbt Python compatibility](https://docs.getdbt.com/faqs/Core/install-python-compatibility)
- [dbt v2 DuckDB status and limitations](https://docs.getdbt.com/docs/local/connect-data-platform/duckdb-setup?version=2)
- [`dbt-duckdb` 1.11.1 release](https://github.com/duckdb/dbt-duckdb/releases/tag/1.11.1)
