select
    order_id,
    customer_id,
    payment_reference,
    status,
    amount_cents,
    updated_at,
    version
from {{ ref('stg_orders') }}
qualify row_number() over (
    partition by order_id
    order by updated_at desc, version desc
) = 1
