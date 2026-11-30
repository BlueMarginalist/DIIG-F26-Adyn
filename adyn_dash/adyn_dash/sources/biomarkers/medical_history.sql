-- Shihyun Kim. BMI and self-reported ancestry from the medical history form, for Q41 (and later Q42/Q43).
-- PLACEHOLDER FIELD NAMES: 'bmi' and 'ancestry' are guesses. Confirm the real keys with
--   select distinct jsonb_object_keys(medical_history_form::jsonb) from medicalhistory;
-- and change only the two keys below. With wrong keys both columns come back empty and the chart shows no data.
select distinct on (customer_id) customer_id,
  case when (medical_history_form::jsonb ->> 'bmi') ~ '^[0-9]+(\.[0-9]+)?$'
       then (medical_history_form::jsonb ->> 'bmi')::float end as bmi,
  nullif(trim(medical_history_form::jsonb ->> 'ancestry'), '') as ancestry
from medicalhistory
where medical_history_form is not null
order by customer_id, completed_date desc nulls last, created_date desc
