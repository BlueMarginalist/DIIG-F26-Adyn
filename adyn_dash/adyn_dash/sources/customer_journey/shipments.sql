-- Morgan Kay, morgan/package.ipynb (morgan_new). The notebook loaded the whole shipments table; only the
-- columns the customer_journey module reads are selected.
select id, order_id, date_shipped, delivered_to_customer_date
from shipments
