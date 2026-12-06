"""Validate and derive the fictional architecture capstone assumptions."""

import argparse
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path

FORMAT_VERSION = "northstar-cart-capstone-v1"
SECONDS_PER_DAY = Decimal(86_400)
BYTES_PER_GB = Decimal(1_000_000_000)
BYTES_PER_TB = Decimal(1_000_000_000_000)
DAYS_PER_MONTH = Decimal(30)


class CapstoneError(ValueError):
    """Invalid or internally inconsistent capstone assumptions."""


def _decimal(value: object, field: str) -> Decimal:
    if isinstance(value, bool):
        raise CapstoneError(f"{field} must be numeric")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise CapstoneError(f"{field} must be numeric") from exc
    if not number.is_finite():
        raise CapstoneError(f"{field} must be finite")
    return number


def _positive(value: object, field: str, *, allow_zero: bool = False) -> Decimal:
    number = _decimal(value, field)
    if number < 0 or (number == 0 and not allow_zero):
        qualifier = "non-negative" if allow_zero else "positive"
        raise CapstoneError(f"{field} must be {qualifier}")
    return number


def load_assumptions(path: Path) -> dict[str, object]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CapstoneError(f"cannot read assumptions {path}: {exc}") from exc
    if not isinstance(document, dict) or document.get("format") != FORMAT_VERSION:
        raise CapstoneError(f"assumptions must use format {FORMAT_VERSION!r}")
    return document


def _rounded(number: Decimal, places: int) -> int | float:
    quantum = Decimal(1).scaleb(-places)
    rounded = number.quantize(quantum)
    return int(rounded) if places == 0 else float(rounded)


def derive(document: dict[str, object]) -> dict[str, object]:
    try:
        horizon = document["planning_horizon_years"]
        company = document["company"]
        sources = document["sources"]
        workloads = document["consumer_workloads"]
        capacity = document["capacity"]
        cost = document["cost_model"]
        sensitivity = document["sensitivity"]
        staffing = document["staffing"]
        recovery = document["recovery_objectives"]
    except KeyError as exc:
        raise CapstoneError("assumptions are missing required top-level fields") from exc
    if type(horizon) is not int or horizon < 1:
        raise CapstoneError("planning_horizon_years must be a positive integer")
    if not isinstance(company, dict) or company.get("fictional") is not True:
        raise CapstoneError("company must be an explicitly fictional object")
    for field in ("commerce_teams", "employees"):
        if type(company.get(field)) is not int or company[field] < 1:
            raise CapstoneError(f"company.{field} must be a positive integer")
    regions = company.get("regions")
    if not isinstance(regions, list) or not regions or not all(
        isinstance(region, str) and region for region in regions
    ):
        raise CapstoneError("company.regions must be a non-empty string list")
    if not isinstance(sources, list) or not sources:
        raise CapstoneError("sources must be a non-empty list")
    if not isinstance(workloads, list) or not workloads:
        raise CapstoneError("consumer_workloads must be a non-empty list")
    if not isinstance(capacity, dict) or not isinstance(cost, dict):
        raise CapstoneError("capacity and cost_model must be objects")

    current_records = Decimal(0)
    horizon_records = Decimal(0)
    current_bytes = Decimal(0)
    horizon_bytes = Decimal(0)
    horizon_peak = Decimal(0)
    source_rows = []
    seen_sources = set()
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            raise CapstoneError(f"sources[{index}] must be an object")
        try:
            name = source["name"]
            owner = source["owner"]
            classification = source["classification"]
            records = _positive(source["records_per_day"], f"sources[{index}].records_per_day")
            size = _positive(source["bytes_per_record"], f"sources[{index}].bytes_per_record")
            growth = _positive(
                source["annual_growth_rate"],
                f"sources[{index}].annual_growth_rate",
                allow_zero=True,
            )
            peak_ratio = _positive(
                source["peak_to_average_ratio"],
                f"sources[{index}].peak_to_average_ratio",
            )
            _positive(
                source["latency_requirement_minutes"],
                f"sources[{index}].latency_requirement_minutes",
            )
        except KeyError as exc:
            raise CapstoneError(f"sources[{index}] is missing {exc.args[0]}") from exc
        if not all(isinstance(item, str) and item for item in (name, owner, classification)):
            raise CapstoneError(f"sources[{index}] names and ownership must be non-empty strings")
        if name in seen_sources:
            raise CapstoneError(f"duplicate source name: {name}")
        seen_sources.add(name)
        projected_records = records * (Decimal(1) + growth) ** horizon
        projected_bytes = projected_records * size
        peak_records = projected_records / SECONDS_PER_DAY * peak_ratio
        current_records += records
        horizon_records += projected_records
        current_bytes += records * size
        horizon_bytes += projected_bytes
        horizon_peak += peak_records
        source_rows.append(
            {
                "name": name,
                "current_records_per_day": _rounded(records, 0),
                "horizon_records_per_day": _rounded(projected_records, 0),
                "horizon_raw_gb_per_day": _rounded(projected_bytes / BYTES_PER_GB, 3),
                "horizon_peak_records_per_second": _rounded(peak_records, 3),
            }
        )

    daily_scan_gb = Decimal(0)
    for index, workload in enumerate(workloads):
        if not isinstance(workload, dict):
            raise CapstoneError(f"consumer_workloads[{index}] must be an object")
        try:
            queries = _positive(
                workload["queries_per_day"], f"consumer_workloads[{index}].queries_per_day"
            )
            scan_gb = _positive(
                workload["average_scan_gb"], f"consumer_workloads[{index}].average_scan_gb"
            )
        except KeyError as exc:
            raise CapstoneError(
                f"consumer_workloads[{index}] is missing {exc.args[0]}"
            ) from exc
        daily_scan_gb += queries * scan_gb

    compression = _positive(capacity.get("compression_ratio"), "capacity.compression_ratio")
    curated_fraction = _positive(
        capacity.get("curated_fraction_of_raw"), "capacity.curated_fraction_of_raw"
    )
    aggregate_fraction = _positive(
        capacity.get("aggregate_fraction_of_raw"), "capacity.aggregate_fraction_of_raw"
    )
    if curated_fraction > 1 or aggregate_fraction > 1:
        raise CapstoneError("capacity fractions must not exceed 1")
    landing_bytes = (
        horizon_bytes
        / compression
        * _positive(capacity.get("landing_retention_days"), "capacity.landing_retention_days")
    )
    curated_bytes = (
        horizon_bytes
        * curated_fraction
        / compression
        * _positive(capacity.get("curated_retention_days"), "capacity.curated_retention_days")
    )
    aggregate_bytes = (
        horizon_bytes
        * aggregate_fraction
        / compression
        * _positive(
            capacity.get("aggregate_retention_days"), "capacity.aggregate_retention_days"
        )
    )
    storage_tb = (landing_bytes + curated_bytes + aggregate_bytes) / BYTES_PER_TB
    daily_scan_tb = daily_scan_gb / Decimal(1000)

    line_items = {
        "baseline_compute": (
            _positive(cost.get("baseline_vcpu"), "cost_model.baseline_vcpu")
            * _positive(
                cost.get("baseline_hours_per_month"), "cost_model.baseline_hours_per_month"
            )
            * _positive(cost.get("vcpu_hour_rate"), "cost_model.vcpu_hour_rate")
        ),
        "burst_compute": (
            _positive(cost.get("burst_vcpu"), "cost_model.burst_vcpu")
            * _positive(
                cost.get("burst_hours_per_month"), "cost_model.burst_hours_per_month"
            )
            * _positive(cost.get("vcpu_hour_rate"), "cost_model.vcpu_hour_rate")
        ),
        "scan": (
            daily_scan_tb
            * DAYS_PER_MONTH
            * _positive(cost.get("scan_rate_per_tb"), "cost_model.scan_rate_per_tb")
        ),
        "storage": (
            storage_tb
            * _positive(
                cost.get("storage_rate_per_tb_month"),
                "cost_model.storage_rate_per_tb_month",
            )
        ),
        "stream": (
            horizon_records
            * DAYS_PER_MONTH
            / Decimal(1_000_000)
            * _positive(
                cost.get("stream_rate_per_million_records"),
                "cost_model.stream_rate_per_million_records",
            )
        ),
        "telemetry": (
            _positive(
                cost.get("telemetry_tb_per_month"), "cost_model.telemetry_tb_per_month"
            )
            * _positive(cost.get("telemetry_rate_per_tb"), "cost_model.telemetry_rate_per_tb")
        ),
        "egress": (
            _positive(cost.get("egress_tb_per_month"), "cost_model.egress_tb_per_month")
            * _positive(cost.get("egress_rate_per_tb"), "cost_model.egress_rate_per_tb")
        ),
        "support_security": _positive(
            cost.get("fixed_support_security_per_month"),
            "cost_model.fixed_support_security_per_month",
        ),
    }
    subtotal = sum(line_items.values(), Decimal(0))
    contingency_rate = _positive(
        cost.get("contingency_rate"), "cost_model.contingency_rate", allow_zero=True
    )
    if contingency_rate > 1:
        raise CapstoneError("cost_model.contingency_rate must not exceed 1")
    if not isinstance(cost.get("currency"), str) or not cost["currency"]:
        raise CapstoneError("cost_model.currency must be a non-empty string")
    _positive(cost.get("one_time_migration_budget"), "cost_model.one_time_migration_budget")
    contingency = subtotal * contingency_rate
    monthly_total = subtotal + contingency
    budget_min = _positive(cost.get("monthly_budget_min"), "cost_model.monthly_budget_min")
    budget_max = _positive(cost.get("monthly_budget_max"), "cost_model.monthly_budget_max")
    if budget_min > budget_max:
        raise CapstoneError("monthly budget minimum must not exceed maximum")

    if not isinstance(staffing, dict) or not staffing:
        raise CapstoneError("staffing must be a non-empty object")
    for field, value in staffing.items():
        _positive(value, f"staffing.{field}")
    if not isinstance(recovery, dict) or not recovery:
        raise CapstoneError("recovery_objectives must be a non-empty object")
    for field, value in recovery.items():
        _positive(value, f"recovery_objectives.{field}")

    if not isinstance(sensitivity, dict) or not sensitivity:
        raise CapstoneError("sensitivity must be a non-empty object")
    sensitivity_totals = {}
    for scenario, multipliers in sensitivity.items():
        if not isinstance(multipliers, dict) or set(multipliers) != set(line_items):
            raise CapstoneError(f"sensitivity {scenario!r} must multiply every cost line")
        scenario_subtotal = sum(
            amount * _positive(multipliers[name], f"sensitivity.{scenario}.{name}")
            for name, amount in line_items.items()
        )
        sensitivity_totals[scenario] = _rounded(
            scenario_subtotal * (Decimal(1) + contingency_rate), 2
        )

    return {
        "sources": source_rows,
        "totals": {
            "current_records_per_day": _rounded(current_records, 0),
            "horizon_records_per_day": _rounded(horizon_records, 0),
            "current_raw_gb_per_day": _rounded(current_bytes / BYTES_PER_GB, 3),
            "horizon_raw_gb_per_day": _rounded(horizon_bytes / BYTES_PER_GB, 3),
            "horizon_peak_records_per_second": _rounded(horizon_peak, 3),
            "daily_scan_tb": _rounded(daily_scan_tb, 3),
        },
        "storage": {
            "landing_tb": _rounded(landing_bytes / BYTES_PER_TB, 3),
            "curated_tb": _rounded(curated_bytes / BYTES_PER_TB, 3),
            "aggregate_tb": _rounded(aggregate_bytes / BYTES_PER_TB, 3),
            "total_storage_tb": _rounded(storage_tb, 3),
        },
        "cost": {
            "currency": cost.get("currency"),
            "line_items": {name: _rounded(value, 2) for name, value in line_items.items()},
            "subtotal": _rounded(subtotal, 2),
            "contingency": _rounded(contingency, 2),
            "monthly_total": _rounded(monthly_total, 2),
            "budget_min": _rounded(budget_min, 2),
            "budget_max": _rounded(budget_max, 2),
            "within_budget": budget_min <= monthly_total <= budget_max,
            "sensitivity_monthly_totals": sensitivity_totals,
        },
    }


def verify(path: Path) -> dict[str, object]:
    document = load_assumptions(path)
    derived = derive(document)
    expected = document.get("expected_derived")
    if not isinstance(expected, dict):
        raise CapstoneError("expected_derived must be an object")
    actual = {
        **derived["totals"],
        "total_storage_tb": derived["storage"]["total_storage_tb"],
        "monthly_cost_with_contingency": derived["cost"]["monthly_total"],
    }
    missing = sorted(set(actual) - set(expected))
    unexpected = sorted(set(expected) - set(actual))
    violations = [
        f"{name}: expected {value!r}, calculated {actual.get(name)!r}"
        for name, value in expected.items()
        if actual.get(name) != value
    ]
    if missing:
        violations.append(f"expected_derived is missing: {', '.join(missing)}")
    if unexpected:
        violations.append(f"expected_derived has unknown fields: {', '.join(unexpected)}")
    if not derived["cost"]["within_budget"]:
        violations.append("base monthly cost is outside the approved budget range")
    return {
        "status": "pass" if not violations else "fail",
        "violations": violations,
        "derived": derived,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assumptions", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = verify(args.assumptions)
    except CapstoneError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    if result["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
