# Module 05 Dependency Assessment

## Confirmed existing dependencies

- Module 01: standard responses, pagination, correlation IDs, platform policy/configuration infrastructure, module registry.
- Module 02: `identity.User` is reused; no new user/authentication model is created. Account status and contact verification are read from the existing user.
- Module 03: `AuthorizationService`, permission registry, roles, scope definitions and `RoleAssignmentService` are reused. Module 05 does not create a parallel RBAC engine.
- Module 04: `UserProfile` and `CustomerProfile` exist and are not duplicated. Creator/publisher profiles are separate business-domain records.

## Missing dependencies and safe treatment

- Module 06 organization management: absent. PublisherProfile stores only optional external `organization_reference` and does not implement organization management.
- Module 07 notifications: absent. No notification delivery is implemented; integration remains an adapter boundary.
- Module 11 media storage: absent. Evidence/avatar/logo references are UUID references only. Upload/content validation fails closed until Module 11 exists.
- Module 24 finance/payouts: absent. Only nullable external payout references are preserved; no financial data is stored.
- Module 44 central audit: absent. Module 05 records local onboarding/status events and uses existing audit patterns as integration preparation.

## Deliberate Module 03 integration gap found

Module 03 originally required an administratively authorized actor for every role assignment. Creator activation and publisher-membership acceptance are system-mediated business workflows. A controlled internal system-assignment path is required so these workflows do not write RBAC tables directly and do not falsely require every applicant/member inviter to possess generic role-assignment administration permission.
