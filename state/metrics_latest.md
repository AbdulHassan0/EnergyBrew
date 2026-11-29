# EnergyBrew collection reliability and volume

Generated: 2026-11-29T22:43:49.797646+00:00
Status: **degraded**
Seven-day pilot complete: **False**
Observed history span: **7.95 days**
RSS scans: **18** (above 80% feed quorum: 18, all feeds connected: 7, below quorum: 0)
Sources whose newest publisher item is within seven days: **7** / 15
RSS transient retries in retained scan history: **6**; recovered source events: **0**
GDELT GAL samples: **67** (successful: 66, degraded: 1, repeated payload fingerprints: 0)
GDELT intervals longer than 15 minutes: **30**
Past 24h GAL potential sampling window covered (upper bound): **9.38%**
Past 24h certainly unobserved time: **1305.0 minutes**
Longest unobserved span in 24h: **262.2 minutes**
Past 7d GAL potential sampling window covered (upper bound): **8.18%**
Potential coverage is NOT proof of complete news indexing or publication-time accuracy.
Gap from seven-day window start to first GAL sample: **123.3 min**
Age of latest successful GAL sample: **0.0 min**

| UTC day | Official scans | GAL samples | Timestamped agency | Specialist RSS | Grid operator | High-signal agency | GDELT first-seen URLs | Release-feed URLs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2026-11-23 | 2 | 8 | 1 | 35 | 1 | 0 | 139 | 20 |
| 2026-11-24 | 2 | 7 | 0 | 34 | 0 | 0 | 118 | 17 |
| 2026-11-25 | 2 | 7 | 4 | 28 | 0 | 1 | 239 | 15 |
| 2026-11-26 | 2 | 8 | 0 | 20 | 0 | 0 | 108 | 10 |
| 2026-11-27 | 2 | 8 | 1 | 20 | 0 | 1 | 170 | 6 |
| 2026-11-28 | 3 | 10 | 0 | 5 | 0 | 0 | 87 | 1 |
| 2026-11-29 | 2 | 8 | 0 | 4 | 0 | 0 | 129 | 1 |

## Feed content age — independent of network connectivity

| Feed | Most recent item in feed | Age (h) | Publication activity |
|---|---|---:|---|
| EIA Congressional Testimony | 2021-11-16T14:00:00+00:00 | 44144.7 | no_publication_in_7d |
| EIA Presentations | 2026-03-04T14:00:00+00:00 | 6488.7 | no_publication_in_7d |
| DOE Hydrocarbons Blog | 2026-10-29T20:16:57+00:00 | 746.4 | no_publication_in_7d |
| DOE Grid Deployment | 2026-10-30T14:42:15+00:00 | 728.0 | no_publication_in_7d |
| DOE Hydrocarbons Releases | 2026-11-04T05:00:00+00:00 | 617.7 | no_publication_in_7d |
| EIA Press Releases | 2026-11-10T17:00:00+00:00 | 461.7 | no_publication_in_7d |
| DOE Energy News | 2026-11-20T22:49:34+00:00 | 215.9 | no_publication_in_7d |
| PJM Inside Lines | 2026-11-23T18:31:53+00:00 | 148.2 | publication_within_7d |
| Offshore Energy News | 2026-11-24T15:38:31+00:00 | 127.1 | publication_within_7d |
| US NRC Nuclear News | 2026-11-25T10:00:00+00:00 | 108.7 | publication_within_7d |
| Utility Dive News | 2026-11-25T16:12:22+00:00 | 102.5 | publication_within_7d |
| European Commission DG Energy | 2026-11-25T23:00:00+00:00 | 95.7 | publication_within_7d |
| EIA Today in Energy | 2026-11-27T14:00:00+00:00 | 56.7 | publication_within_7d |
| OilPrice.com News | 2026-11-29T22:00:00+00:00 | 0.7 | publication_within_7d |
| Federal Register notices | 2026-11-30T05:00:00+00:00 | -6.3 | future_dated_anomaly |

Some regulator and testimony feeds are naturally intermittent; an old item does not imply collection failure.


## Sources recovered on latest RSS run
- None recorded on latest scan

## Individual feed failures
- Offshore Energy News: 10 consecutive failures; last successful scan: 2026-11-25T00:52:03.757060+00:00

## Warnings
- 55 observed GAL intervals exceeded 15 minutes
- 24h GAL sampled-window coverage upper bound is 9.38% (1305.0 min not sampled)
- 11 RSS scans had incomplete source connectivity
- Seven-day GAL pilot start has an unobserved index window
- Seven-day operating pilot is not yet complete

No scan activity is **unknown coverage**, not proof that no market news occurred.
GDELT GAL RSS pubDate is a provider timestamp and may reflect publisher metadata or index observation; original publication time remains unverified.
Even complete scan history is not proof of complete industry coverage.
