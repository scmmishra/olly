# Equivalence, profile stock

1,000,000 log lines and 200,000 spans over 3 days, seed 1, 10 runs of each query. ClickHouse 26.12.13.5.

## The two ClickHouse load paths

| signal | rows, direct | rows, collector | same content |
|---|---|---|---|
| logs | 1000000 | 1000000 | yes |
| traces | 200000 | 200000 | yes |

## Queries

| query | runs | equal | answer sizes | largest relative difference | first difference |
|---|---|---|---|---|---|
| service_newest_100 | 10 | 10 | 100 | 0.0000% | - |
| service_errors_newest_100 | 10 | 10 | 100 | 0.0000% | - |
| service_30m_newest_100 | 10 | 10 | 57 to 100 | 0.0000% | - |
| pod_newest_100 | 10 | 10 | 100 | 0.0000% | - |
| rare_attribute_newest_100 | 10 | 10 | 100 | 0.0000% | - |
| substring_in_token_newest_100 | 10 | 10 | 100 | 0.0000% | - |
| rare_phrase | 10 | 10 | 1 | 0.0000% | - |
| rare_token | 10 | 10 | 1 | 0.0000% | - |
| request_id | 10 | 10 | 1 | 0.0000% | - |
| count_common_substring | 10 | 10 | 1 | 0.0000% | - |
| spans_by_trace_id | 10 | 10 | 4 to 11 | 0.0000% | - |
| trace_endpoint | 10 | 10 | 6 to 31 | 0.0000% | - |
| count_by_service_minute_1h | 10 | 10 | 748 to 776 | 0.0000% | - |
| count_by_service_minute_all | 10 | 10 | 54,682 to 54,696 | 0.0000% | - |
| count_by_severity | 10 | 10 | 24 | 0.0000% | - |
| span_duration_by_service | 10 | 10 | 17 | 0.7519% | - |
| distinct_users_by_service | 10 | 10 | 20 | 0.9245% | - |
| error_count_by_service | 10 | 10 | 20 | 0.0000% | - |

Allowed relative difference: 4% for the distinct count and 2% for the p99, because each engine may use an estimate. Every other value must be equal to 9 digits. Rows are compared with all their fields.
