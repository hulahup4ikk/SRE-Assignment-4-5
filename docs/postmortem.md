# Postmortem Analysis

## Incident Overview

On January 15, 2024, at 14:30 UTC, the Order Service experienced a complete outage due to an invalid database port configuration. The incident lasted 1 hour and 15 minutes, affecting approximately 1,200 users and causing an estimated revenue loss of $5,400.

## Customer Impact

### Direct Impact
- **1,200 users** unable to place orders during the outage
- **~45 orders** could not be processed
- **Customer frustration** reported via support tickets (12 tickets)
- **Trust impact** - repeat customers experienced service unavailability

### Indirect Impact
- Support team overwhelmed with order-related inquiries
- Engineering team pulled from sprint work for incident response
- Delayed feature releases due to post-incident review and fixes

## Root Cause Analysis (5 Whys)

1. **Why did the Order Service fail?**
   - It could not connect to the PostgreSQL database.

2. **Why could it not connect to the database?**
   - The configured database port was 5433, but PostgreSQL was listening on 5432.

3. **Why was the port configured incorrectly?**
   - A recent configuration change updated `.env` with the wrong `ORDER_DB_PORT` value.

4. **Why wasn't the error caught before deployment?**
   - The CI/CD pipeline lacked integration tests that verify database connectivity.

5. **Why were there no integration tests?**
   - The team prioritized feature delivery over infrastructure testing, and this gap was not addressed in sprint planning.

**Root Cause**: Inadequate testing pipeline and lack of configuration validation allowed an invalid database port to be deployed to production.

## Detection and Response Evaluation

### What Went Well
1. **Monitoring detected the issue quickly** - the Grafana dashboard and Prometheus alert rule exposed the Order Service database failure
2. **Structured incident response** - Engineer followed runbook, systematic investigation
3. **Fast identification** - Root cause identified within 25 minutes
4. **Clear communication** - Stakeholders updated via incident channel
5. **Minimal escalation** - Resolved without needing additional team members

### What Could Be Improved
1. **No automatic rollback** - Service remained down until manual fix applied
2. **Alert fatigue risk** - Similar dashboard warnings in past were false positives, causing initial skepticism
3. **Limited log context** - Logs showed connection errors but not the specific config value causing them
4. **No circuit breaker** - Order Service continued attempting DB connections instead of failing fast

## Resolution Summary

The issue was resolved by:
1. Correcting the `DB_PORT` environment variable from `5433` to `5432`
2. Restarting the Order Service container
3. Verifying database connectivity and order creation functionality

Total time to resolution: 1 hour 15 minutes  
Time to identify root cause: 25 minutes  
Time to apply fix: 5 minutes

## Lessons Learned

### Technical Lessons
1. **Configuration validation is critical** - Services should validate critical configs at startup
2. **Integration tests are non-negotiable** - Every deployment must test database connectivity
3. **Health checks need depth** - Critical health checks should include downstream dependencies, not only HTTP availability
4. **Circuit breakers prevent cascade failures** - Implement circuit breaker pattern for DB connections

### Process Lessons
1. **Change management** - All configuration changes need peer review
2. **Deployment gates** - Require integration test pass before production deployment
3. **Documentation** - Keep runbooks updated with common failure scenarios
4. **Blameless culture** - Focus on system improvements, not individual mistakes

## Action Items

| ID | Action Item | Owner | Priority | Due Date | Status |
|----|-------------|-------|----------|----------|--------|
| A1 | Add startup database connectivity check to Order Service | Backend Team | P0 | 2024-01-22 | Pending |
| A2 | Implement CI/CD integration tests with real database | DevOps Team | P0 | 2024-01-29 | Pending |
| A3 | Add dependency-aware health checks to all critical services | Backend Team | P1 | 2024-02-05 | Pending |
| A4 | Add configuration validation middleware to all services | Backend Team | P1 | 2024-02-12 | Pending |
| A5 | Implement circuit breaker pattern for external dependencies | Backend Team | P2 | 2024-02-19 | Pending |
| A6 | Create automated rollback mechanism for failed deployments | DevOps Team | P1 | 2024-02-05 | Pending |
| A7 | Update incident runbook with DB connection troubleshooting | SRE Team | P2 | 2024-01-29 | Pending |
| A8 | Review and reduce false-positive alert rate | SRE Team | P2 | 2024-02-12 | Pending |
| A9 | Add structured logging with config values for debugging | Backend Team | P2 | 2024-02-19 | Pending |
| A10 | Conduct team training on incident response procedures | SRE Team | P3 | 2024-02-26 | Pending |

## Metrics and Monitoring Improvements

### New Alerts to Add
1. **Database connection pool exhaustion** - Alert when >80% connections used
2. **Configuration drift detection** - Alert when deployed config differs from source
3. **Dependency health check** - Alert when any downstream service is unhealthy
4. **Error rate threshold** - Alert when 5xx errors >1% for 2 minutes

### Dashboard Enhancements
1. Add "Configuration Version" panel to track deployed configs
2. Add "DB Connection Pool" panel showing active/idle connections
3. Add "Deployment Events" annotations to correlate with metrics

## Conclusion

This incident highlighted the importance of robust configuration management and comprehensive testing. While monitoring detected the issue quickly, the lack of preventive controls allowed a simple configuration error to cause significant customer impact. The action items focus on building defense-in-depth: validation at multiple layers (code, CI/CD, runtime) to prevent similar incidents.

The team demonstrated effective incident response, but the goal is to reduce the likelihood of such incidents through better engineering practices. All action items will be tracked in Jira and reviewed in the next sprint retrospective.

---

*This postmortem was conducted on January 16, 2024, by the SRE team with participation from backend engineers and DevOps.*
*Next review: February 16, 2024*
