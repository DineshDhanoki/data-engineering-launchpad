select
    cast(updated_at as date) as revenue_date,
    count(*) as paid_orders,
    sum(amount_cents) as revenue_cents
from {{ ref('current_orders') }}
where status = 'paid'
group by cast(updated_at as date)
