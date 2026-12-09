from .base import ProfileAdapter


class Module04ProfileAdapter(ProfileAdapter):
    """Module 04 integration point.

    Organization records intentionally reference only AUTH_USER_MODEL. Profile
    data remains owned by apps.users and is never duplicated here.
    """
