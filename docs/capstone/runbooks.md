# Operational runbooks

Every page names an incident commander (IC), records a timeline, protects evidence, and posts a
status update at least every 30 minutes for severity 1/2 incidents. The IC coordinates; responders
do not make unreviewed source-data edits to “fix” dashboards.

## Freshness or late data

**Trigger:** freshness page, source-position gap, or missing manifest. **Primary:** source owner.
**Secondary:** platform ingestion. **Decision owner:** affected data-product owner.

1. Confirm the SLI and consumer impact; declare severity and IC.
2. Compare producer position/manifest, connector checkpoint, landing object, and curated watermark.
3. Check recent contract/deploy changes and whether the source is late versus the platform stalled.
4. If positions are missing, stop that partition. Do not advance checkpoints or synthesize events.
5. If data is merely late, preserve event time and replay through the ordinary idempotent path.
6. Reconcile count, value, and last position before republishing. Mark late partitions explicitly.
7. Product owner chooses wait, serve last-known-good with a banner, or disable the product.
8. Close only after freshness is good for two thresholds and downstream lineage is reconciled.

Escalate to source leadership after 30 minutes, SRE at projected RTO breach, and finance immediately
for order monetary impact. Follow-up: quantify error-budget spend and add a prevention action.

## Correctness or reconciliation

**Trigger:** count/value threshold, missing partition, or consumer report. **Primary:** product owner.
**Secondary:** analytics engineering. **Decision owner:** Finance Analytics for monetary products.

1. Freeze promotion of the affected product alias; keep last-known-good version available.
2. Identify the smallest affected source-position/time/region range through lineage.
3. Re-run independent source totals. Separate expected late data from duplicates, loss, and logic.
4. If code caused the breach, rollback the artifact. If input caused it, quarantine only the invalid
   range and coordinate source correction.
5. Replay from the last reconciled checkpoint into a new version; never mutate published history in
   place.
6. Require count ≤0.01%, amount ≤0.05%, zero missing partitions, and consumer smoke tests before
   promotion. Finance signs off material corrections.
7. Communicate corrected periods and whether earlier decisions used bad data.

## Serving availability

**Trigger:** eligible query success or latency exhausts error budget. **Primary:** serving on-call.

1. Confirm scope by region/product/identity and rule out policy-denied queries from the eligible SLI.
2. Shed non-production and runaway queries; preserve finance, incident, and privacy workloads.
3. Roll back the last serving/config change if correlated and within the tested rollback window.
4. Scale only within the approved cost ceiling; the IC records any emergency budget exception.
5. If recovery will exceed 60 minutes, publish cached last-known-good dashboards with timestamp.
6. Validate query correctness and access policy before declaring recovery.

## Regional outage

**Trigger:** region unavailable or projected RTO/RPO breach. **Primary:** SRE. **IC:** SRE lead.

1. Declare the failed region and freeze cross-region policy changes.
2. Preserve regional ingestion positions and verify the last replicated approved aggregate/metadata
   checkpoint. Restricted raw data does not fail over outside its allowed region.
3. Route approved aggregate consumers to the recovery region; show freshness watermark and degraded
   status. Regional restricted workloads remain unavailable if policy-compliant capacity is absent.
4. Restore regional metadata, then curated snapshots, then replay landing/log data from the last
   verified checkpoint. Target RPO ≤60 minutes and RTO ≤240 minutes.
5. Reconcile before write traffic or product aliases return. Security verifies identity and keys.
6. Fail back in a planned window after 24 hours stable; do not run active writers in both regions
   unless the product was designed and tested for it.

## Schema break

**Trigger:** unknown major version, semantic mismatch, classification change, or parse spike.
**Primary:** producer. **Secondary:** analytics engineering.

1. Reject/quarantine the new version; keep the prior compatible product version.
2. Identify affected descendants and consumers through field-level lineage.
3. Producer supplies corrected data or an approved versioned contract plus backfill plan.
4. Run consumer fixtures, access/classification policy, and reconciliation in isolation.
5. Product owner schedules dual-read/cutover. Never coerce an unknown field silently.

## Privacy or security incident

**Trigger:** restricted data in an unauthorized region/product/log, suspicious export, or credential
misuse. **Primary:** security incident commander. **Accountable:** privacy officer.

1. Page security/privacy immediately; begin containment within 30 minutes. Preserve audit evidence.
2. Revoke implicated identities/tokens, stop affected exports, and isolate—not delete—evidence.
3. Use lineage and audit logs to determine data classes, subjects, regions, recipients, and duration.
4. Privacy/legal counsel decides notification and regulatory actions; engineers do not improvise
   legal conclusions.
5. Remove unauthorized copies through the approved deletion workflow, rotate keys if needed, and
   verify policy before reopening.
6. Track recovery and communications separately from forensic evidence. Complete a retrospective
   and control validation before closure.

## Spend anomaly

**Trigger:** 70/85/100% product thresholds or platform forecast above USD 220,000. **Primary:** FinOps
delegate. **Decision owner:** Head of Data Platform; executive approval above USD 260,000.

1. Attribute change by product, environment, query, compute pool, storage, egress, and telemetry.
2. Stop orphan/non-production work first; cap runaway queries and duplicate backfills.
3. Do not stop incident, privacy, recovery, or revenue-critical paths automatically.
4. Confirm whether demand is legitimate, a regression, or compromised identity.
5. Record savings, consumer impact, and revised forecast; create an owner/date for structural work.
