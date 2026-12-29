SET search_path TO demo_20261229_060656_13db4a;
-- Run in psql. Only dispatch-ready visits are sent to technicians.
SELECT t.name AS technician, s.service_date, s.slot, v.id AS visit,
       c.name AS customer, v.status, v.reason
FROM schedule s
JOIN technicians t ON t.id = s.technician_id
JOIN visits v ON v.id = s.visit_id
JOIN customers c ON c.id = v.customer_id
WHERE s.service_date = ((CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Kolkata')::date + 1)::text
  AND s.dispatch_ready = 1
ORDER BY t.id, s.slot;
