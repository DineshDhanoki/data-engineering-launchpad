# Primary references

Reviewed 2026-12-07. These sources support methods and terminology; they do not certify the
fictional Northstar design or its numbers. Tool/service behavior and standards can change, so
re-check sources before using the capstone for a real decision.

## Architecture and diagrams

- [C4 model](https://c4model.com/) — context/container vocabulary and hierarchical software
  architecture communication.
- [GitHub Docs: creating diagrams](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/creating-diagrams)
  — GitHub-rendered Mermaid fenced blocks. Because visual diagrams are not sufficient for every
  reader, the capstone also supplies adjacent text alternatives.

## Reliability and service levels

- [Google SRE Workbook: implementing SLOs](https://sre.google/workbook/implementing-slos/)
  — defining SLIs/SLOs from user-visible behavior.
- [Google SRE Workbook: alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)
  — error-budget/burn-rate alert reasoning. Northstar's exact page/ticket thresholds are fictional
  policy choices, not copied defaults.

## Security, privacy, and incident response

- [NIST Cybersecurity Framework 2.0](https://www.nist.gov/cyberframework)
  — govern, identify, protect, detect, respond, and recover outcomes.
- [NIST Privacy Framework](https://www.nist.gov/privacy-framework)
  — risk-based privacy engineering/governance vocabulary.
- [NIST SP 800-61 Rev. 3](https://csrc.nist.gov/pubs/sp/800/61/r3/final)
  — current incident-response recommendations integrated with CSF 2.0. It superseded Rev. 2 in
  April 2025; the capstone intentionally cites Rev. 3.

## Metadata, lineage, and cost governance

- [OpenLineage object model](https://openlineage.io/docs/spec/object-model/)
  — an open model for job/run/dataset lineage events. The reference design requires lineage
  outcomes but does not mandate this implementation.
- [FinOps Framework principles](https://www.finops.org/framework/principles/)
  — ownership, timely accessible cost data, and value-oriented decisions. Northstar's thresholds
  and unit rates remain fictional.

## Data change and replay concepts

- [PostgreSQL logical decoding concepts](https://www.postgresql.org/docs/current/logicaldecoding-explanation.html)
  — ordered change streams, persisted positions, and the possibility of repeated changes after a
  crash. The capstone is database/vendor-neutral and does not require PostgreSQL.

## Source-use boundary

No vendor list price, benchmark, legal interpretation, or service availability claim is used in the
numerical model. Before real implementation, replace synthetic unit rates and policy assumptions
with procurement evidence, counsel-approved requirements, measured workloads, and tested service
limits.
