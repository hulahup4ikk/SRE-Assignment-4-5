# Incident Response Report

## Incident Summary

| Field | Details |
|-------|---------|
| **Incident ID** | INC-2024-001 |
| **Title** | Order Service Database Connection Failure |
| **Severity** | P1 - Critical |
| **Status** | Resolved |
| **Start Time** | 2024-01-15 14:30 UTC |
| **End Time** | 2024-01-15 15:45 UTC |
| **Duration** | 1 hour 15 minutes |
| **Reporter** | On-call Engineer |

## Impact Assessment

### Affected Services
- **Order Service** - Complete outage
- **User-facing impact** - Users unable to place orders
- **Downstream impact** - Chat service message delivery delayed

### Impact Metrics
- **Users Affected**: ~1,200 active users
- **Orders Lost**: Estimated 45 orders
- **Revenue Impact**: ~$5,400 estimated loss
- **Error Rate**: 100% on /api/orders/* endpoints

## Severity Classification

**P1 - Critical**
- Core business functionality (order creation) completely unavailable
- No workaround available for users
- Direct revenue impact

## Timeline of Events

| Time (UTC) | Event | Actor |
|------------|-------|-------|
| 14:30:00 | Grafana dashboard showed Order database health = DISCONNECTED | Grafana |
| 14:32:15 | Prometheus alert `OrderServiceDatabaseDisconnected` moved to pending/firing | Prometheus |
| 14:35:00 | Engineer acknowledged the monitoring signal and began investigation | On-call Engineer |
| 14:40:00 | Confirmed order-service container running but returning 503 errors | On-call Engineer |
| 14:45:00 | Checked order-service logs, found DB connection timeout errors | On-call Engineer |
| 14:50:00 | Verified PostgreSQL container is healthy and accepting connections | On-call Engineer |
| 14:55:00 | Compared environment variables, discovered DB_PORT=5433 (should be 5432) | On-call Engineer |
| 15:00:00 | Identified root cause: Invalid `ORDER_DB_PORT` value in `.env` | On-call Engineer |
| 15:05:00 | Restored `ORDER_DB_PORT=5432` in `.env` | On-call Engineer |
| 15:10:00 | Restarted order-service container | On-call Engineer |
| 15:15:00 | Health checks passing, metrics normalizing | On-call Engineer |
| 15:30:00 | Verified order creation functionality via UI and API | On-call Engineer |
| 15:45:00 | Incident declared resolved, monitoring for 30 minutes | On-call Engineer |

## Root Cause Analysis

### Problem
The Order Service was configured with an incorrect database port (`ORDER_DB_PORT=5433` instead of `5432`) in the runtime `.env` configuration. This caused all database connection attempts to fail with connection timeout errors.

### Contributing Factors
1. **Lack of validation**: No startup validation of database connectivity before accepting requests
2. **Configuration drift**: Recent deployment changed port without updating all references
3. **Insufficient testing**: Deployment pipeline did not include integration tests with actual database

### Technical Details
```
Error: psycopg2.OperationalError: connection to server at "postgres" (172.18.0.2), port 5433 failed: Connection refused
```

## Mitigation Steps

1. **Immediate**: Fixed DB_PORT environment variable from 5433 to 5432
2. **Short-term**: Restarted order-service container to pick up corrected configuration
3. **Verification**: Tested order creation endpoint to confirm resolution

## Resolution Confirmation

- [x] Order Service health check returns 200 OK
- [x] Database connections successful (confirmed via metrics)
- [x] Order creation API responding correctly
- [x] Grafana showing Order database health = CONNECTED
- [x] No error spikes in Prometheus
- [x] End-to-end user journey tested successfully

## Evidence

### Before Incident
- All services healthy in Grafana
- Normal request rates and response times
- Zero database connection errors

### During Incident
- order-service health: DOWN
- order_db_connection_errors_total: >50 errors/minute
- 503 errors on /api/orders/* endpoints

### After Resolution
- All services healthy
- Error rate returned to zero
- Normal order processing resumed
