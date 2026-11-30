-- Morgan Kay, morgan/package.ipynb (morgan_new). The notebook loaded the whole samples table; only the
-- columns the customer_journey module reads are selected.
select id, shipment_id, kind, status, received_by_lab_date
from samples
