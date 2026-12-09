# Branch hierarchy

Branches belong to institutions and cannot exist independently. Branch creation and
activation require active parent institution and organization states.

## Invariants

- branch code is unique per institution
- at most one active primary branch per institution
- operational end date cannot precede start date
- a closed branch cannot be edited or reactivated through normal transitions
- active branches under suspended parents are suspended by institution lifecycle workflows

Setting a branch as primary is transactional and first clears the prior primary flag.
The partial unique database constraint remains the final protection under concurrency.

## Integrity validation

`validate_organization_hierarchy` and the Celery integrity task report:

- institutions referencing legal entities from the wrong organization
- active institutions under inactive organizations
- active branches under inactive institutions
- live legal entities under closed organizations
