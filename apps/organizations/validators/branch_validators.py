from django.core.exceptions import ValidationError


def validate_branch_parent_active(institution):
    if institution.operational_status in {"suspended", "deactivated", "closed"}:
        raise ValidationError(
            "A branch cannot be active while its parent institution is not active."
        )


def validate_operational_window(start_date, end_date):
    if start_date and end_date and end_date < start_date:
        raise ValidationError({"operational_end_date": "End date cannot be before start date."})
