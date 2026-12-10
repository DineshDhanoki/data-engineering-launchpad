# Data Engineering Launchpad

An open-source, hands-on path from your first SQL query to designing reliable data platforms. Start with the runnable order-processing pipeline, then work through the [SQL lab](labs/02-sql/README.md), [roadmap](docs/roadmap.md), [interview bank](docs/interviews.md), and [contribution guide](CONTRIBUTING.md).

> This is a growing curriculum, not a claim that one repository can teach every tool or guarantee an interview outcome. The first release focuses on transferable fundamentals. Cloud, streaming, and distributed-system modules are planned and need contributors.

## Who is this for?

| Experience | Start here | Evidence to build |
| --- | --- | --- |
| New to data engineering | Python, SQL, files, and the first pipeline | Run it, explain each table, write a new test |
| ~2 years | Incremental loads, data quality, orchestration, CI | Handle late updates and failure recovery |
| ~4 years | Platform design, performance, contracts, cost | Design an observable multi-team pipeline |
| ~6+ years | Architecture and leadership | Defend trade-offs, migration, governance, incident response |

These are study tracks, not strict job-title or age gates. See [roadmap](docs/roadmap.md) for milestones.

## Run the first lab

Requires Python 3.11–3.14; no third-party runtime packages or cloud account. CI tests this support range on Ubuntu and tests Python 3.13 on Windows.

Run the same contributor check as CI from the repository root.

```bash
python -m launchpad.preflight
```

It runs the unit tests and verifies Lab 01 ingest, replay, and revenue using a
temporary database. Use `python -m unittest discover -s tests -v` for the
unit tests alone. To explore the first lab manually on macOS or Linux, run
the commands below. On Windows, replace the `/tmp/...` path with a local
path such as `launchpad-orders.db`.

```bash
python3 -m launchpad.pipeline run --input labs/01-orders/orders.csv --db /tmp/launchpad-orders.db
python3 -m launchpad.pipeline report --db /tmp/launchpad-orders.db
python3 -m launchpad.pipeline check --db /tmp/launchpad-orders.db --as-of 2026-01-04T12:00:00+00:00
```

Run `run` twice and compare the report: the result should not double-count orders. Edit a row's `updated_at` and status to see how the latest state and revenue change. The lab uses synthetic data only.

The flow is `CSV -> validated bronze_orders -> latest silver_orders -> daily_revenue`. It validates the entire file before writing, rejects conflicting records with the same event key, commits atomically, and recomputes derived tables from a deterministic latest-record rule. The `check` command opens that database read-only and reports deterministic reconciliation and freshness JSON. See the [lab guide](labs/01-orders/README.md) for exercises and limitations and the [reconciliation runbook](docs/reconciliation-runbook.md) for failure investigation.

Need more than the four-row sample? The standard-library [synthetic order
generator](docs/synthetic-order-generator.md) creates reproducible valid or
intentionally invalid Lab 01 CSVs plus a machine-readable expectation manifest.
Generated files belong under the ignored `generated/` directory.

To rehearse schema evolution without a registry service, use the executable
[data-contract compatibility lab](labs/03-contracts/README.md). It compares
versioned contracts, validates representative records, and walks through
consumer-first, producer-first, verification, and rollback decisions.

To practice historical dimensional modeling, use the standard-library
[SCD Type 2 lab](labs/04-scd2/README.md). It covers stable event keys,
half-open intervals, late arrivals, idempotent replay, equal-time ordering,
integrity checks, and as-of joins with fictional customer/order fixtures.

To practice snapshot handoff and ordered change recovery, use the standard-library
[CDC replay lab](labs/05-cdc/README.md). It covers insert/update/delete events,
durable checkpoints, duplicate delivery, source-position gaps, transactional
failure injection, restart, and expected-state reconciliation.

To measure columnar layout trade-offs without unsupported speed claims, use the optional
[Parquet partition benchmark](labs/06-parquet/README.md). It generates deterministic
synthetic orders, compares unpartitioned and month-partitioned datasets, records repeated
timings and machine context, and requires query-plan evidence for pruning.

To practice model boundaries and data testing with an isolated optional dependency, use the local
[dbt + DuckDB lab](labs/07-dbt/README.md). It builds typed staging/current/revenue models, proves
schema and relationship tests, deliberately introduces a schema-valid revenue defect, and verifies
failure plus deterministic recovery without credentials or external services.

To practice operational response when a pipeline succeeds but publishes incorrect business data,
use the executable [data-incident recovery game day](labs/08-incident-game-day/README.md). It
provides bounded synthetic evidence, rollback/replay and forward-repair paths, interruption-safe
recovery, machine-checked final state, communication templates, and an evidence-based answer key.

For senior/lead architecture practice, use the [data-platform architecture capstone](docs/capstone/README.md).
Its fictional multi-region scenario includes machine-checked assumptions, accessible diagrams,
contracts and ownership, SLOs/runbooks, capacity and cost sensitivity, ADRs, staged migration,
failure analysis, an incident retrospective, a 90-day plan, and an evidence-based rubric.

## What is in this release

- Tested pipeline/modeling labs plus a senior data-platform architecture capstone.
- Four experience-based learning tracks with explicit outcomes.
- Interview questions with answer rubrics, not memorized scripts.
- [Engineering standards](docs/engineering-standards.md) for future labs.
- Community contribution, conduct, security, and issue templates.
- CI that runs unit tests and an end-to-end smoke check.

## What is not yet implemented

Airflow orchestration, streaming, a cloud deployment, a distributed warehouse, dashboards, and real production data are roadmap items—not features we pretend to have. The optional local dbt lab teaches model/test boundaries, not a production dbt deployment. Start with an [issue](.github/ISSUE_TEMPLATE/learning-module.md) if you want to help build one.

## Why these practices?

This curriculum treats retries and deterministic re-runs as first-class concerns, consistent with [Apache Airflow's best-practices guide](https://airflow.apache.org/docs/apache-airflow/stable/best-practices.html). The testing and transformation track follows [dbt's data-testing guidance](https://docs.getdbt.com/docs/build/data-tests) and [dbt's project best practices](https://docs.getdbt.com/best-practices). Tool-specific guidance can change; contributors should link primary documentation and record when a module was reviewed.

## License and community

MIT licensed. See [LICENSE](LICENSE), [CONTRIBUTING.md](CONTRIBUTING.md), and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Please do not commit credentials, private datasets, or real customer records.
