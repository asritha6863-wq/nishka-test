
## 13/10/2026 — pt.362 lesson
- NEVER delete with a broad `$regex` on free-text fields (e.g. "Kochi") in shared prod collections (`notifications`). Match on ids (trip_id / reference_id / number) only. Two security notifications were deleted by accident and restored from `security_events`.
