# Contracts, governance, security, and service ownership

## Source contracts

Each contract is versioned in source control and registered before production publication. The
producer owns semantic truth; the platform owns reliable transport; the named data-product owner
owns consumer fitness.

| Source and grain | Key/order/delete | Required fields and classification | Producer owner | Data-product owner |
| --- | --- | --- | --- | --- |
| `checkout_events`: one customer checkout action | `event_id`; regional log position; tombstone for consent withdrawal | event time, region, pseudonymous session, action, tokenized cart; confidential-pseudonymous | Checkout | Product Analytics |
| `order_cdc`: one committed order mutation | `order_id` + source LSN/position; explicit delete | order state, currency, amount, tokenized customer, commit time; restricted | Orders | Finance Analytics |
| `catalog_snapshot`: one product at snapshot version | `product_id` + manifest version; absence is not deletion without manifest flag | category, availability, price band, effective time; internal | Catalog | Merchandising Analytics |
| `support_exports`: one ticket version | `ticket_id` + `updated_at`; deletion manifest | case category, region, redacted text features, subject key; restricted | Customer Support | Support Analytics |

Every contract declares schema, field meaning, nullability, classification, owner, retention class,
region, event time, delivery time, uniqueness rule, compatibility policy, and sample synthetic
records. Additive optional fields require consumer verification; removal, rename, type narrowing,
classification downgrade, or semantic change requires a new major version and migration plan.

## Ownership and RACI

| Activity | Accountable | Responsible | Consulted | Informed |
| --- | --- | --- | --- | --- |
| Source semantics and compatibility | Domain engineering lead | Domain producer | Product owner, governance | Platform on-call |
| Connector, checkpoint, and replay | Head of Data Platform | Platform ingestion pair | Domain producer, SRE | Consumers |
| Curated transformation and tests | Analytics engineering lead | Assigned analytics engineer | Domain steward | Platform on-call |
| Product SLO and access approval | Data-product owner | Product team | Security/privacy, consumers | Governance |
| Regional/privacy policy | Privacy officer | Governance + security | Legal counsel, domain steward | Platform and product owners |
| Incident command | SRE lead | Current incident commander | Affected owners, security | Executives/status channel |
| Cost forecast and anomaly response | Head of Data Platform | FinOps delegate | Finance, product owners | Engineering leadership |

“Platform owns everything” is explicitly rejected. An alert without a producing owner, consuming
owner, and platform escalation path cannot enter production.

## Lineage and change control

Lineage is emitted at source ingestion, transformation, product publication, and consumer-serving
boundaries. It records dataset/version, code revision, run/event positions, input/output fields,
region, classification, quality result, and owner. The global catalog stores metadata only.

Change workflow:

1. Producer proposes a contract version with compatibility classification and synthetic example.
2. CI checks syntax, required metadata, known consumers, and field-level classification changes.
3. Breaking changes require consumer acknowledgements, dual-read fixtures, a cutover date, and an
   owner-approved rollback.
4. Runtime rejects unknown major versions to quarantine; it never guesses a mapping.
5. Lineage impact analysis identifies descendants before retention, access, or schema changes.

## Quality gates

| Gate | Blocking checks | Non-blocking evidence | Failure destination |
| --- | --- | --- | --- |
| Envelope/landing | auth, checksum, schema major, region, event key, source-position continuity | arrival delay distribution | Reject/quarantine before curated write |
| Bronze/normalized | parse/type validity, duplicate conflict, delete representation | null/skew/drift profiles | Restricted quarantine partition |
| Curated | key uniqueness, referential rules, partition completeness, count/value reconciliation | distribution and anomaly scores | Hold product version; retain prior good version |
| Publish | classification/lineage/owner/SLO present, policy tests, consumer smoke query | cost forecast | Do not promote alias/version |
| Post-publish | freshness, correctness, availability SLIs | usage and unit cost | Page/ticket according to error-budget policy |

Quarantine is not a permanent data lake. Restricted records inherit the shortest source retention,
are access-limited to incident responders, and are purged within seven days unless an approved
incident hold names an owner and expiry.

## Access model

- Workforce SSO and MFA are mandatory; workloads use short-lived identities. Shared users and
  long-lived access keys are prohibited.
- Roles grant a product and operation (`read`, `publish`, `admin`), while attributes constrain
  region, purpose, team, classification, and expiry.
- Restricted access requires product-owner and privacy approval, expires after 30 days, and is
  re-certified quarterly. Internal access expires after 90 days.
- Direct identifiers remain in regional restricted zones. Analysts receive tokenized identifiers;
  broad aggregates enforce the product's minimum group-size policy.
- Exports over 1 GB, restricted-column queries, cross-region reads, failed policy checks, and
  break-glass use create immutable audit events and security review signals.
- Break-glass grants last at most one hour, require an incident ID, page security, and receive a
  next-business-day review.

## Security, privacy, and retention controls

| Control | Concrete policy | Verification | Owner |
| --- | --- | --- | --- |
| Encryption | TLS in transit; platform-managed encryption at rest; separate regional keys for restricted zones; annual key rotation and tested emergency rotation | Quarterly configuration evidence and restore using current key | Security |
| Secrets | Workload identity first; remaining secrets in managed secret store, rotated ≤90 days | Weekly long-lived credential scan | Platform security |
| Data minimization | Payment credentials never enter analytics; support text is redacted before curated publication | Contract and DLP test block promotion | Privacy + source owner |
| Retention | Landing 30 days; curated detailed data 400 days; aggregates seven years; quarantine seven days; audit logs 400 days | Daily expiry job plus monthly orphan scan | Governance |
| Deletion | Lineage-driven regional deletion/tombstone workflow; completion evidence within 30 days under fictional policy | Weekly sampled end-to-end deletion test | Privacy operations |
| Backup/DR | Encrypted regional metadata backup every 15 minutes; curated snapshot hourly; cross-region approved aggregates hourly | Quarterly restore and annual regional exercise | SRE |
| Vulnerability/change | Signed artifacts, dependency scanning, two-person production approval, emergency change retrospective in 2 business days | CI and monthly evidence review | Platform lead |
| Incident response | Severity, commander, evidence preservation, communications, containment and recovery criteria follow the internal plan | Semiannual tabletop; annual technical exercise | Security + SRE |

These are Northstar policies, not legal advice. Counsel decides actual notification, residency,
retention, and subject-right obligations.

## SLOs and alerts

All SLOs use a rolling 30-day window unless stated. A “good freshness window” means the latest
successfully reconciled event/partition is no older than the threshold. Planned maintenance counts
as bad unless the product owner explicitly removes the consumer promise before the window.

| Product/SLI | Objective | Page condition | Ticket condition | Primary owner | Runbook |
| --- | --- | --- | --- | --- | --- |
| Checkout curated freshness ≤5 min | 99.0% of 5-minute windows | lag >15 min for 10 min or projected budget exhaustion <24h | >20% monthly budget consumed in 7 days | Checkout on-call | [Freshness](runbooks.md#freshness-or-late-data) |
| Orders curated freshness ≤15 min | 99.9% of 5-minute windows | lag >30 min or source-position gap | >10% budget consumed in 7 days | Orders on-call | [Freshness](runbooks.md#freshness-or-late-data) |
| Catalog snapshot complete ≤6h | 99.0% of daily windows | two consecutive manifests missing | one miss | Catalog owner | [Freshness](runbooks.md#freshness-or-late-data) |
| Order daily count difference ≤0.01% and amount difference ≤0.05% | 99.9% of daily partitions; zero unapproved material finance difference | amount difference >0.10% or any unexplained missing partition | smaller breach | Finance Analytics | [Correctness](runbooks.md#correctness-or-reconciliation) |
| Governed BI query success | 99.9% of eligible queries | success <99% for 15 min | projected budget exhaustion <7d | Analytics serving on-call | [Availability](runbooks.md#serving-availability) |
| Regional analytics recovery | RPO ≤60 min; RTO ≤240 min per declared outage | declaration immediately pages SRE/platform/security | exercise finding | SRE | [Regional outage](runbooks.md#regional-outage) |

Alerts include product, region, last good version/position, current lag/difference, recent deploys,
owner, dashboard, lineage impact, and runbook. Pages represent actionable user or budget risk;
diagnostic symptoms remain dashboards or tickets.

## Spend controls

- Every workload carries product, owner, environment, region, and cost-center tags; untagged
  production work is denied after a 24-hour remediation window.
- Product owners receive weekly unit cost (`cost / million source records`, `cost / TB scanned`) and
  forecast. The platform council reviews monthly.
- Warn at 70% and 85% of monthly product budget; block non-production burst at 100%; never
  automatically stop privacy, recovery, or revenue-critical workloads.
- A forecast above USD 220,000 requires a documented optimization owner. Above USD 260,000 requires
  executive approval or workload reduction before expansion.
- Commitments longer than the migration rollback window require architecture-council approval.

The numerical model and sensitivity are in [capacity-cost.md](capacity-cost.md).
