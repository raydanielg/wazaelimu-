# Module 07 operational runbooks

## Startup validation

```bash
python manage.py migrate
python manage.py bootstrap_notifications
python manage.py verify_notifications
python manage.py check
```

Schema generation must report zero errors. Existing operation-ID/enum warnings outside Module 07 may remain until older modules are cleaned up.

## Routine reconciliation

```bash
python manage.py reconcile_notifications
python manage.py retry_failed_notifications
python manage.py cleanup_expired_notifications
```

Investigate non-zero stuck outbox rows, dead letters and repeated `provider_unavailable` errors before retrying broadly.

## Celery processes

At minimum run one worker and beat. Beat schedules outbox processing every 30 seconds, schedule execution every minute, retry sweeps every five minutes and cleanup every fifteen minutes.

## Incident response

- Provider outage: inspect attempt error distribution, disable noisy retry jobs if necessary, reconcile after provider recovery, then retry temporary failures.
- Template incident: create corrected draft version, preview it, publish through an MFA-authorized operator, verify rendered output.
- Token/device incident: revoke one device or all user devices through owner endpoints; investigate unexpected shared-device ownership changes.
- Suspected secret exposure: rotate internal service token, provider token and webhook secrets; audit internal event/webhook use.
- Backlog growth: scale workers, inspect database locks, confirm beat is running and inspect oldest pending outbox rows.

## Dead letters

Dead letters are not automatically retried forever. Use admin retry only after fixing destination/provider/template causes. Repeated dead letters require incident review.
