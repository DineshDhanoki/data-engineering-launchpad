with actual as (
    select revenue_date, paid_orders, revenue_cents
    from {{ ref('daily_revenue') }}
),
expected as (
    select revenue_date, paid_orders, revenue_cents
    from {{ ref('expected_daily_revenue') }}
)
select
    coalesce(actual.revenue_date, expected.revenue_date) as revenue_date,
    actual.paid_orders as actual_paid_orders,
    expected.paid_orders as expected_paid_orders,
    actual.revenue_cents as actual_revenue_cents,
    expected.revenue_cents as expected_revenue_cents
from actual
full outer join expected using (revenue_date)
where actual.revenue_date is null
   or expected.revenue_date is null
   or actual.paid_orders != expected.paid_orders
   or actual.revenue_cents != expected.revenue_cents
