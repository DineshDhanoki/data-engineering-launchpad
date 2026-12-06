# Architecture, data flows, and trust boundaries

This is a cloud-agnostic reference design. “Managed” means the fictional company delegates routine
service operation under a reviewed contract; it does not select or endorse a vendor.

## System context

```mermaid
flowchart LR
    Customer[Customers] --> Commerce[Regional commerce systems]
    Staff[Support and operations] --> Commerce
    Commerce --> Platform[Northstar data platform]
    Platform --> BI[Finance and executive BI]
    Platform --> Product[Product analytics]
    Platform --> DS[Data science features]
    Platform --> Support[Support analytics]
    Owners[Domain owners and stewards] --> Platform
    Security[Security, privacy, and governance] --> Platform
```

### Text alternative for the system-context diagram

Customers and staff interact with regional commerce systems. Those systems send approved data to
the Northstar data platform. The platform publishes governed products to finance/executive BI,
product analytics, data science, and support analytics. Domain owners/stewards define contracts and
quality expectations; security, privacy, and governance define and audit policy. Consumers never
connect directly to operational databases through this platform.

## Container view

```mermaid
flowchart TB
    subgraph Sources[Operational trust boundary]
      Checkout[Checkout events]
      Orders[Order databases]
      Catalog[Catalog service]
      Tickets[Support exports]
    end

    subgraph Regional[Regional restricted-data boundary]
      Connectors[Contract-aware connectors]
      Log[Durable regional event log]
      Landing[Encrypted regional landing]
      Transform[Regional validation and transforms]
      Curated[Regional curated products]
      Quarantine[Restricted quarantine]
    end

    subgraph Control[Global control boundary - metadata only]
      CatalogMeta[Catalog, contracts, and lineage]
      Orchestrator[Orchestration and policy]
      Observability[SLO, audit, and cost telemetry]
    end

    subgraph Shared[Approved shared analytics boundary]
      Aggregates[Pseudonymous and aggregate products]
      Warehouse[Interactive analytics serving]
      Feature[Approved feature serving]
    end

    subgraph Consumers[Consumer identity boundary]
      Dashboards[Dashboards]
      Analysts[Analysts]
      Scientists[Data scientists]
      SupportUsers[Support analysts]
    end

    Checkout --> Connectors
    Orders --> Connectors
    Catalog --> Connectors
    Tickets --> Connectors
    Connectors --> Log --> Landing --> Transform
    Transform --> Curated
    Transform -->|invalid or policy failure| Quarantine
    Curated -->|approved export| Aggregates
    Aggregates --> Warehouse
    Aggregates --> Feature
    CatalogMeta -. contracts and lineage .-> Connectors
    CatalogMeta -. policy .-> Transform
    Orchestrator -. schedules and checkpoints .-> Transform
    Observability -. signals .-> Orchestrator
    Warehouse --> Dashboards
    Warehouse --> Analysts
    Feature --> Scientists
    Warehouse --> SupportUsers
```

### Text alternative for the container diagram

Four operational sources cross into a regional restricted-data boundary only through
contract-aware connectors. Streaming changes first enter a durable regional log; batch data enters
the same encrypted regional landing contract. Validation and transformation publish regional
curated products or route invalid/policy-violating records into restricted quarantine. Only
approved pseudonymous or aggregate products cross into shared analytics, where the warehouse and
feature-serving layer serve identity-controlled consumers. A separate global control boundary holds
metadata, contracts, lineage, orchestration state, SLO/audit signals, and cost telemetry—not raw
restricted customer records.

## Critical flows

1. **Order change:** a regional connector validates envelope version and source position, appends
   the event to the regional log, persists it to landing, reconciles positions, then materializes a
   curated order. The checkpoint advances in the same sink transaction or under an idempotent key.
2. **Daily catalog snapshot:** the source publishes a manifest and checksum. Landing verifies both,
   records lineage, and atomically replaces only the declared partition after quality gates pass.
3. **Cross-region product:** a regional privacy policy removes direct identifiers, validates allowed
   dimensions and minimum aggregation, then publishes a versioned export. Raw EU/support rows do not
   follow it.
4. **BI query:** workforce identity maps to a governed role, purpose, region, row filter, and column
   mask. Query/audit/cost events go to the control plane; results remain in the approved boundary.
5. **Deletion request:** the privacy workflow resolves governed subject keys regionally, issues
   deletion/tombstone tasks to each registered lineage descendant, verifies completion, and retains
   only the policy-approved audit proof.

## Trust-boundary controls

| Boundary crossing | Required controls | Deny/stop condition | Owner |
| --- | --- | --- | --- |
| Operational source → connector | Mutual workload identity, schema/version, event key, checksum or source position | Unknown schema, reused key with changed payload, position gap | Domain team |
| Connector/log → landing | Encryption in transit/at rest, regional key, immutable object key, malware check for files | Wrong region/key, integrity mismatch | Platform on-call |
| Landing → curated | Contract tests, reconciliation, classification tags, lineage, quarantine | Quality threshold or classification missing | Analytics engineering |
| Regional → shared | Approved product contract, pseudonymization/aggregation, egress allowlist, privacy review | Restricted/direct identifier detected | Privacy owner |
| Shared → consumer | SSO/MFA, least privilege, purpose and region policy, row/column controls, audit | Expired grant, unapproved purpose, export threshold | Product owner + security |
| Control plane → data plane | Short-lived workload identity and scoped API; no raw payloads in logs | Long-lived credential or payload-bearing telemetry | Platform security |

The design deliberately separates metadata from restricted data so global orchestration is possible
without silently centralizing regional records. Regional isolation increases duplicated operations
and recovery complexity; [ADR-003](adrs/003-regional-data-boundaries.md) records that trade-off.
