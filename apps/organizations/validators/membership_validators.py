from django.core.exceptions import ValidationError


def validate_membership_window(valid_from, valid_until):
    if valid_from and valid_until and valid_until <= valid_from:
        raise ValidationError({"valid_until": "Membership expiry must be after the start time."})


def validate_not_self_membership_action(actor, membership, action):
    if actor and membership.user_id == actor.id:
        raise ValidationError(f"You cannot {action} your own membership through this operation.")
