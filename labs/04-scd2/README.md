# Lab 04: deterministic Slowly Changing Dimension Type 2

This lab builds a customer dimension with complete, half-open validity intervals and joins
synthetic orders to the customer version valid when each order occurred. It uses Python 3.11+,
SQLite, and only the standard library. Complete Lab 01 first and be comfortable with business
keys, surrogate keys, window-style ordering, and idempotent replay.

## Learning objectives

After the lab you should be able to:

- distinguish a stable source event key, customer business key, and warehouse surrogate key;
- explain and verify half-open intervals: `effective_from <= time < effective_to`;
- rebuild affected intervals when a late event arrives between existing versions;
- make identical delivery and whole-file replay idempotent;
- reject conflicting or ambiguous events instead of silently selecting one;
- perform an as-of join and reconcile the dimension with its event ledger.

All names and records are fictional. The fixture simulates already captured customer changes; it is
not a CDC reader, warehouse migration framework, or recommendation for every production system.

## Event and dimension contracts

`initial-events.csv` has one row per delivered source event:

| Field | Meaning |
| --- | --- |
| `event_id` | Stable delivery/event key. An identical duplicate is a no-op; changed payload is an error. |
| `customer_id` | Customer business key and dimension natural key. |
| `effective_at` | Time the customer state became valid, normalized to UTC. |
| `source_order` | Non-negative source ordering value used only to break equal-time changes. |
| `customer_name`, `segment` | Versioned attributes in this teaching dimension. |

The dimension has one row per selected customer version. `customer_sk` is a deterministic hash of
the customer, boundary, and winning event; `effective_to` is the next selected boundary and is null
only for the current row. Intervals are half-open. Exactly one current row is required per customer.

Two events may share `effective_at`; the greater `source_order` wins at that boundary. If both time
and order are equal, the input is ambiguous and the transaction fails. `cust-003` demonstrates the
valid tie-break. Superseded equal-time events remain in the event ledger for audit but do not create
zero-length dimension rows.

## Run the baseline and replay

From the repository root:

```bash
python3 -m launchpad.scd2 apply \
  --input labs/04-scd2/initial-events.csv --db generated/scd2.db
python3 -m launchpad.scd2 verify --db generated/scd2.db
python3 -m launchpad.scd2 show --db generated/scd2.db
```

The first apply reports six delivered rows, five unique/stored events, four dimension rows, and
three current customers. Verification reports `"status": "pass"`. Run the same apply command
again: `inserted_events` becomes zero, while all stored and dimension counts remain unchanged.

## Apply the late arrival

The late fixture places a `cust-001` state at 2026-02-01 between its January and March versions:

```bash
python3 -m launchpad.scd2 apply \
  --input labs/04-scd2/late-arriving-events.csv --db generated/scd2.db
python3 -m launchpad.scd2 verify --db generated/scd2.db
```

Only `cust-001` is rebuilt. Its January row now ends at February, the new `growth` row spans
February to March, and the March `enterprise` row remains current. Other customers and their
surrogate keys are unchanged. Replaying either fixture remains a no-op.

## As-of join

```bash
python3 -m launchpad.scd2 as-of \
  --db generated/scd2.db --orders labs/04-scd2/orders.csv
```

`ord-001`, `ord-002`, and `ord-003` join to `cust-001` segments `consumer`, `growth`, and
`enterprise`, respectively. `ord-002` occurs exactly at the February boundary and therefore joins
the new interval. `ord-005` joins the higher-ordered equal-time `cust-003` version.

## Intentional failure and recovery

The broken fixture reuses `evt-c1-001` with a different segment:

```bash
python3 -m launchpad.scd2 apply \
  --input labs/04-scd2/conflicting-event.csv --db generated/scd2.db
```

It exits `2` and names the conflicting event. The transaction rolls back, so `verify` still passes.
Do not edit or delete the ledger to hide the conflict: correct the producer/event key, then replay
the unchanged valid fixture. The tests additionally inject an ambiguous same-time/same-order event
and prove it rolls back.

Run all automated scenarios with:

```bash
python3 -m unittest tests.test_scd2 -v
python3 -m launchpad.preflight
```

## Teardown and limitations

Delete only the generated local database:

```bash
rm generated/scd2.db
```

The lab rebuilds every interval for each affected customer, which prioritizes clarity over scale.
It does not implement bitemporal history, soft/hard deletion, GDPR erasure, concurrent writers,
warehouse-specific `MERGE`, distributed processing, schema migration, or inferred identity
matching. SQLite serializes writes differently from a production warehouse. Deterministic hashes
are stable teaching keys, not a claim that hashed natural keys are universally preferable.

Primary references reviewed 2026-12-04 (UTC):

- [Kimball Group: Slowly Changing Dimension Type 2](https://www.kimballgroup.com/2008/09/slowly-changing-dimensions-part-2/)
- [SQLite transaction behavior](https://www.sqlite.org/lang_transaction.html)
- [SQLite partial indexes](https://www.sqlite.org/partialindex.html)
- [SQLite date/time values](https://www.sqlite.org/lang_datefunc.html)
