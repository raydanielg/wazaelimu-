# Disaster Recovery

## Current recovery posture

PostgreSQL contains authoritative media metadata and object storage contains bytes. A consistent recovery requires both. If metadata exists without bytes, reconciliation can detect missing objects and delivery remains blocked. If bytes exist without metadata, they are not deliverable because no authoritative lifecycle/ownership state exists.

## Implemented recovery aids

- durable upload/job state in PostgreSQL
- processing-job timeout reconciliation
- expired-upload cleanup
- object existence reconciliation
- scan and access history records

## Required production plan — NOT ESTABLISHED

The following remain undecided/untested:

- bucket versioning and object-lock/immutability policy
- cross-region or backup replication
- PostgreSQL PITR and object-storage consistency point
- restoration ordering for database and objects
- RPO/RTO targets
- restoration drills
- provider-account compromise recovery
- quarantine/evidence preservation requirements

No disaster-recovery certification is claimed.
