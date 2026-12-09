from apps.identity.models import User


def user_by_email(email):
    return User.objects.filter(email=User.objects.normalize_email_identifier(email)).first()


def user_by_phone(phone_number):
    return User.objects.filter(
        phone_number=User.objects.normalize_phone_identifier(phone_number)
    ).first()
