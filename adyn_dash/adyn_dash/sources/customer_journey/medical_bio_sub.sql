-- Morgan Kay, morgan/package.ipynb (morgan_new). The notebook loaded the whole medicalbiosubmissions table; only the
-- columns the customer_journey module reads are selected.
select customer_id, completion
from medicalbiosubmissions
