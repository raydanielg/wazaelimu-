# Architecture

Module 08 owns taxonomy only. It reuses identity, RBAC, common responses/pagination, PostgreSQL and existing app conventions. It does not define User, Institution, Organization, Resource or notification models.

Core layers: marketplace categories/tags, education levels/stages/grades, curriculum framework/version/learning area/subject mappings, aliases and audit/import tracking. Services expose validation and snapshot contracts for the future resource module.
