# ADR-002: separate durable columnar storage from interactive serving

- **Status:** Proposed
- **Decision owners:** Architecture council and analytics engineering lead
- **Review date:** 2026-12-06

## Context

The platform needs inexpensive replayable history, regional restricted zones, 17.6 TB/day of
consumer scans, and governed interactive dashboards. Year-three modeled persistent data is 26.454
TB before operational headroom. One system optimized simultaneously for immutable landing,
long-retention history, transformations, and interactive concurrency would couple failure and cost.

## Options considered

1. **Warehouse-only.** Simple consumer experience and governance surface, but expensive/awkward raw
   replay and stronger coupling between ingestion, transformation, and serving.
2. **Object-storage tables queried directly for everything.** Durable and flexible, but interactive
   concurrency, workload isolation, and predictable dashboard latency need additional engineering.
3. **Self-managed distributed lakehouse stack.** Maximum control, but exceeds the six-person
   platform team's credible operating capacity during migration.
4. **Regional object-storage landing/curated plus separate managed serving for approved products.**
   Adds publication and reconciliation boundaries but separates durability from serving workload.

## Decision

Use encrypted regional object storage with open columnar files and versioned table metadata for
landing/curated history. Publish only approved regional or shared products into a separate managed
interactive serving layer. Publication is versioned and reconciled; consumers use product aliases,
not raw paths. Engine/vendor selection remains a procurement exercise, not part of this capstone.

## Consequences

Positive:

- replay and retention do not depend on serving uptime;
- serving can scale/isolate interactive workloads independently;
- versioned products support dual-run and alias rollback;
- storage formats reduce dependence on one query service.

Negative/risk:

- two consistency surfaces require explicit publication and reconciliation;
- duplicated curated/serving data increases storage and deletion scope;
- open formats do not eliminate catalog/engine compatibility work;
- small files and poor partitioning can erase expected scan benefits.

## Reversal trigger

Reopen if serving publication causes more than 20% of correctness incidents for two consecutive
quarters, duplicates more than 30% of monthly run rate, or a single governed service meets landing,
replay, interactive SLO, regional-policy, and exit requirements at lower verified cost. Reversal
must retain versioned rollback and an export test for all governed products.
