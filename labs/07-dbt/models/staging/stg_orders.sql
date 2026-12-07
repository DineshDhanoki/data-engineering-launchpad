{% set fixture = var('orders_fixture', 'orders_valid') %}

select
    cast(order_id as varchar) as order_id,
    cast(customer_id as varchar) as customer_id,
    cast(payment_reference as varchar) as payment_reference,
    cast(status as varchar) as status,
    cast(amount_cents as bigint) as amount_cents,
    cast(updated_at as timestamp) as updated_at,
    cast(version as integer) as version
from {{ ref(fixture) }}
