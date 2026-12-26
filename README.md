# data_pipeline

Rejected product rows are exported to `data/rejected/` as CSV files when a batch
is ingested. Each file contains the batch ID, the original input columns, and a
`reject_reason` column. Re-running an identical file also recreates the export
from the rejection records already stored in SQLite if needed.