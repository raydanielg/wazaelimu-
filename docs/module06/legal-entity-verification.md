# Legal entities and verification

Legal entities are organization-scoped records. A legal entity cannot move across
organizations and an institution may reference only a legal entity belonging to its
parent organization.

## Sensitive data

`registration_number` and `tax_reference` are encrypted using the identity service
encryption helpers. Deterministic digests preserve uniqueness without exposing raw
values. API serializers return `null` for these fields unless the caller has the
scoped `legal_entities.view_sensitive_data` permission with the required Module 03
security context.

## Material changes

Changing legal identity material creates history. Changes to registration/tax/legal
identity fields after verification reset verification to pending and open a fresh
verification case.

## Verification

Evidence may be controlled references today. Media asset references require Module 11
and fail closed until that integration exists. Verification completion updates the
entity verification state without bypassing organization lifecycle constraints.
