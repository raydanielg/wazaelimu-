from apps.organizations.models import Branch, Institution, LegalEntity, Organization


class HierarchyService:
    def organization_tree(self, organization):
        institutions = list(
            organization.institutions.prefetch_related("branches").select_related("legal_entity")
        )
        return {
            "organization": organization,
            "legal_entities": list(organization.legal_entities.all()),
            "institutions": [
                {"institution": institution, "branches": list(institution.branches.all())}
                for institution in institutions
            ],
        }

    def integrity_report(self):
        findings = []
        for institution in Institution.objects.select_related("organization", "legal_entity"):
            if (
                institution.legal_entity
                and institution.legal_entity.organization_id != institution.organization_id
            ):
                findings.append(
                    {
                        "type": "institution_legal_entity_mismatch",
                        "institution": str(institution.id),
                    }
                )
            if (
                institution.organization.operational_status != "active"
                and institution.operational_status == "active"
            ):
                findings.append(
                    {
                        "type": "active_institution_under_inactive_organization",
                        "institution": str(institution.id),
                    }
                )
        for branch in Branch.objects.select_related("institution"):
            if branch.status == "active" and branch.institution.operational_status != "active":
                findings.append(
                    {"type": "active_branch_under_inactive_institution", "branch": str(branch.id)}
                )
        for entity in LegalEntity.objects.select_related("organization"):
            if (
                entity.organization.operational_status == "closed"
                and entity.operational_status not in {"inactive", "suspended"}
            ):
                findings.append(
                    {
                        "type": "live_legal_entity_under_closed_organization",
                        "legal_entity": str(entity.id),
                    }
                )
        return {
            "valid": not findings,
            "findings": findings,
            "organizations": Organization.objects.count(),
            "institutions": Institution.objects.count(),
            "branches": Branch.objects.count(),
        }
