from django.contrib.auth.password_validation import validate_password


def validate_identity_password(password, user=None):
    validate_password(password, user=user)
    return password
