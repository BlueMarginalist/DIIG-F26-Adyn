-- Morgan Kay, morgan/package.ipynb (morgan_new). The notebook loaded the whole resultvalues table; only the
-- columns the customer_journey module reads are selected.
select id, dna_sample_id, "values", adyn_approved, por_approved, customer_viewed_date
from resultvalues
