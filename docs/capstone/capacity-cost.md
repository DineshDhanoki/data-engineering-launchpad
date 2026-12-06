# Capacity and cost model

All rates are fictional planning inputs in [`assumptions.json`](assumptions.json), not vendor prices
or purchase recommendations. Decimal GB/TB units are used. Recalculate with:

```bash
python3 -m launchpad.capstone --assumptions docs/capstone/assumptions.json
```

## Source projection

For source `s` and three-year horizon `y`:

```text
horizon_records_s = current_records_s × (1 + annual_growth_s)^y
horizon_raw_bytes_s = horizon_records_s × bytes_per_record_s
horizon_peak_s = horizon_records_s / 86,400 × peak_to_average_s
```

| Source | Current records/day | Annual growth | Year-3 records/day | Year-3 raw GB/day | Year-3 peak records/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Checkout events | 40,000,000 | 50% | 135,000,000 | 162.000 | 6,250.000 |
| Order CDC | 8,000,000 | 35% | 19,683,000 | 35.429 | 683.438 |
| Catalog snapshot | 5,000,000 | 20% | 8,640,000 | 7.776 | 150.000 |
| Support exports | 1,000,000 | 25% | 1,953,125 | 4.883 | 45.211 |
| **Total** | **54,000,000** | mixed | **165,276,125** | **210.088** | **7,128.649** |

The combined peak is the conservative sum of source peaks; real peaks may not coincide. Network,
serialization, retries, compaction, indexes, and temporary processing require headroom beyond raw
payload. The design initially provisions 2× year-three modeled peak and load-tests 1.5× that
provision before cutover; it does not infer CPU from record count alone.

## Consumer scans

| Workload | Queries/day | Average scan/query | Daily scan |
| --- | ---: | ---: | ---: |
| Executive dashboards | 600 | 5 GB | 3.0 TB |
| Product analytics | 1,200 | 8 GB | 9.6 TB |
| Data-science features | 100 | 50 GB | 5.0 TB |
| **Total** | **1,900** | mixed | **17.6 TB** |

Average scan is not a concurrency model. Admission control is sized separately with captured
concurrency/latency traces; the query-cost estimate uses 17.6 TB/day.

## Retention capacity

The model applies year-three daily volume to every retention day, a deliberately conservative
steady-state approximation. Compression is 3:1; curated detailed rows are 55% of raw bytes and
aggregates 5%.

```text
landing = year3_raw / 3 × 30 days                         = 2.101 TB
curated = year3_raw × 0.55 / 3 × 400 days                = 15.406 TB
aggregate = year3_raw × 0.05 / 3 × 2,555 days            = 8.946 TB
total modeled persistent data                            = 26.454 TB
```

Add 35% operational headroom for compaction, backfill staging, and recovery copies when reserving
capacity, yielding a planning envelope of 35.713 TB. That headroom is not added to the base storage
cost line so reviewers can see the distinction; a production budget should decide whether it is
used continuously or temporarily.

## Monthly run-rate estimate at year three

| Line | Formula | Monthly USD |
| --- | --- | ---: |
| Baseline compute | 900 vCPU × 730 h × $0.12 | $78,840.00 |
| Burst/backfill compute | 600 vCPU × 240 h × $0.12 | $17,280.00 |
| Query scan | 17.6 TB/day × 30 × $5/TB | $2,640.00 |
| Persistent storage | 26.453607 TB × $30/TB-month | $793.61 |
| Stream operations | 165.276125M/day × 30 × $0.08/M | $396.66 |
| Telemetry | 20 TB/month × $250/TB | $5,000.00 |
| Egress | 80 TB/month × $60/TB | $4,800.00 |
| Support/security allocation | fixed planning input | $45,000.00 |
| **Subtotal** | | **$154,750.27** |
| 20% contingency | subtotal × 0.20 | **$30,950.05** |
| **Total** | | **$185,700.33** |

The total is inside the USD 180,000–260,000 monthly range but only 3.2% above its floor. The large
baseline-compute and fixed-support assumptions deserve procurement validation; cheap storage does
not mean the overall platform is cheap. People costs are excluded from monthly service run rate and
are planned through team capacity and the one-time migration budget.

## Sensitivity analysis

Each scenario multiplies named cost lines in `assumptions.json`; contingency remains 20%.

| Scenario | Explicit response | Monthly USD | Budget implication |
| --- | --- | ---: | --- |
| Base | No multiplier | $185,700.33 | Within range |
| Source volume +50% | baseline 1.2×; burst/scan/storage/stream 1.5×; telemetry/egress 1.25× | $220,228.09 | Within range; optimization plan required above $220k |
| Scan volume 2× | scan line 2× | $188,868.33 | Within range; illustrates scan is not dominant here |
| Compute rate +25% | baseline and burst 1.25× | $214,536.33 | Within range; commitment/architecture review |

These are scenario responses, not elasticity laws. A real 50% volume increase might change
concurrency, file counts, compression, support, or architecture discontinuously. Reviewers should
add at least one scenario that breaks the USD 260,000 ceiling and state what demand is deferred.

## One-time migration budget

| Allocation | USD | Control |
| --- | ---: | --- |
| Internal engineering capacity allocation | $420,000 | milestone and opportunity-cost review |
| Temporary dual-run infrastructure | $90,000 | auto-expiry after observation window |
| External review/training | $100,000 | fixed deliverables; no platform lock-in |
| Security/privacy and recovery exercises | $50,000 | evidence required before cutover |
| Migration contingency | $90,000 | architecture-council approval |
| **Total** | **$750,000** | matches approved one-time budget |

## Cost decision rules

Weekly forecasts use cost per million ingested records and per TB scanned. A forecast above
$220,000 needs an optimization owner and date; above $260,000 stops expansion until an executive
approves a revised budget or product owners reduce workload. Savings cannot bypass SLO, retention,
security, or recovery controls. Long-term commitments are delayed until dual-run exit criteria prove
the chosen architecture and the rollback window closes.
