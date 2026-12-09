class Module02IdentityAdapter:
    def destination(self, user, channel):
        if channel == "email":
            return user.email if user.email_verified_at else None
        if channel == "sms":
            return user.phone_number if user.phone_verified_at else None
        return str(user.id)
