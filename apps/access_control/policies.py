PRIVILEGED_ROLE_CODES = {"administrator", "super_administrator", "finance_officer", "reviewer_moderator"}
APPROVAL_REQUIRED_ROLE_CODES = PRIVILEGED_ROLE_CODES


def role_requires_privileged_workflow(role):
    return bool(role.is_privileged or role.code in PRIVILEGED_ROLE_CODES)


def maker_checker_applies(role):
    return role_requires_privileged_workflow(role)
