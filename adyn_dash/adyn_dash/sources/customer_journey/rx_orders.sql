-- Morgan Kay, morgan/package.ipynb (morgan_new). The notebook loaded the whole rxorders table; only the
-- columns the customer_journey module reads are selected.
select id, customer_id
from rxorders
