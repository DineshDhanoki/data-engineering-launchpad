# Lab 05: deterministic CDC replay and recovery

This lab simulates a snapshot-to-change-log handoff into a local SQLite target. It teaches
ordered source positions, insert/update/delete semantics, durable checkpoints, duplicate
delivery, failure recovery, and reconciliation. It uses Python 3.11+ and only the standard
library. Complete Lab 01 first and understand stable business keys and idempotent writes.

The fixture is deliberately a CDC simulation. It does not read a database WAL/binlog, connect to
Kafka, or claim distributed exactly-once delivery.

## Learning objectives

After the lab you should be able to:

- define the entity and event grain of a change stream;
- explain why the snapshot cutoff and first log position must be contiguous;
- make exact redelivery idempotent without accepting changed payloads;
- keep a target mutation and checkpoint advancement in one transaction;
- stop at a source-position gap and restart from the last safe checkpoint;
- reconcile the target to an independently committed expected-state fixture.

## Contracts and ordering

`snapshot.csv` has one row per current customer at source position 100. `customer_id` is the stable
business key. The snapshot contains only fictional names and segments.

`changes.csv` has one row per delivered source event:

| Field | Contract |
| --- | --- |
| `source_position` | Non-negative source offset. New events increase by exactly one; delivery order may repeat an old position only for an exact duplicate. |
| `event_id` | Stable event key. Reusing it at another position or with another payload is a conflict. |
| `operation` | `insert`, `update`, or `delete`. |
| `customer_id` | Customer business key; one event mutates one customer. |
| `customer_name`, `segment` | Required for insert/update and empty for delete. |

The event grain is one source mutation at one position. Insert requires an absent key, update and
delete require an existing key, and delete removes the current target row. The committed event
ledger retains delete evidence. The fixture repeats position 102 byte-for-byte to demonstrate
duplicate delivery; it creates no second target mutation or ledger row.

Each new event uses a separate SQLite transaction. The target mutation, event-ledger insert, and
checkpoint update commit together. Earlier events remain safely committed if a later position
fails. This is local transactional atomicity, not a distributed exactly-once guarantee.

## Load the snapshot and replay

From the repository root:

```bash
python3 -m launchpad.cdc snapshot \
  --input labs/05-cdc/snapshot.csv --through-position 100 --db generated/cdc.db
python3 -m launchpad.cdc replay \
  --input labs/05-cdc/changes.csv --db generated/cdc.db
python3 -m launchpad.cdc verify \
  --db generated/cdc.db --expected labs/05-cdc/expected-final.csv
python3 -m launchpad.cdc show --db generated/cdc.db
```

Snapshot output reports three rows and checkpoint 100. Replay reports seven delivered events, six
applied events, one duplicate, checkpoint 106, and four target rows. Verification reports
`"status": "pass"`: `cust-003` is deleted, and the other rows match `expected-final.csv`.

Run the replay command again. All seven deliveries are duplicates, `applied_events` is zero, and
both checkpoint 106 and target rows are unchanged.

## Inject failure between target write and checkpoint

Start with a fresh database, load the snapshot, then run:

```bash
python3 -m launchpad.cdc replay \
  --input labs/05-cdc/changes.csv --db generated/cdc.db --fail-after-target 103
```

The command exits 2 intentionally. Positions 101 and 102 remain committed. Position 103's target
update, ledger insert, and checkpoint advancement all roll back, so the checkpoint is 102 and
`cust-002` still has its snapshot segment. Restart with the ordinary replay command: positions
101/102 are validated as exact duplicates, then positions 103–106 apply safely.

## Stop at a gap and recover

With another fresh snapshot database, run:

```bash
python3 -m launchpad.cdc replay \
  --input labs/05-cdc/changes-with-gap.csv --db generated/cdc.db
```

Positions 101–103 commit, then position 105 fails because 104 is missing. The checkpoint remains
103. Do not manually advance it or invent a replacement event. Recover the missing source range,
then replay `changes.csv`; its earlier events validate as duplicates before 104–106 complete.

`conflicting-event.csv` reuses position/event 101 with a changed segment. After 101 is committed,
replaying this file fails without changing the target, ledger, or checkpoint.

## Tests, teardown, and limitations

Run the focused and repository-wide checks:

```bash
python3 -m unittest tests.test_cdc -v
python3 -m launchpad.preflight
```

Delete only the generated local database when finished:

```bash
rm generated/cdc.db
```

The lab assumes a single ordered source partition, one writer, dense integer positions, a fixed
schema, and current-state target rows. It does not implement schema evolution, tombstone
retention policy, snapshot chunking, log compaction, bitemporal history, cross-partition ordering,
concurrent consumers, poison-event quarantine, or throughput measurement. SQLite transaction and
locking behavior differs from a production source, broker, and warehouse. The expected-state CSV
is useful for this deterministic exercise; a real reconciliation system needs independently
derived controls appropriate to its volume and failure model.

Primary references reviewed 2026-12-05 (UTC):

- [SQLite transactions](https://www.sqlite.org/lang_transaction.html)
- [SQLite isolation](https://www.sqlite.org/isolation.html)
- [PostgreSQL logical decoding concepts](https://www.postgresql.org/docs/current/logicaldecoding-explanation.html)
- [Debezium change-event records](https://debezium.io/documentation/reference/stable/connectors/postgresql.html#postgresql-events)
