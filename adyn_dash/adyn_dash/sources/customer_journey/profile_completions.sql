-- Morgan Kay, morgan/package.ipynb (morgan_new). The notebook loaded the whole profilecompletions table; only the
-- columns the customer_journey module reads are selected.
select customer_id, complete
from profilecompletions
