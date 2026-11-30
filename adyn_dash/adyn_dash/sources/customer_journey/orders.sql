-- Morgan Kay, morgan/package.ipynb (morgan_new). The notebook loaded the whole orders table; only the
-- columns the customer_journey module reads are selected.
select id, customer_id, date_order_paid, por_approved, adyn_approved
from orders
