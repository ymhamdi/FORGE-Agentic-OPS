# pipelines/: data plane

Spark Structured Streaming medallion lakehouse on Delta Lake.

Planned (Phase 1, detectors in Phase 2):

- **Bronze:** raw telemetry events, a rescued-data column and an ingestion timestamp.
- **Silver:** dedupe on `event_id` with a watermark, unit normalization, range expectations.
- **Gold:** 1-minute windows, KPIs (electrical efficiency, chiller COP, overall energy utilization) and the energy-balance residual.
- **Sentinel:** no LLM. v0 thresholds the residual and emits `incident.open` with the Gold table version pinned; v1 adds VAE and XGBoost detectors.

Status: not started.
