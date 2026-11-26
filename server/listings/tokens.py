from django.contrib.auth.tokens import PasswordResetTokenGenerator


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    """Single-use token: it stops validating once the account is verified.
    Expiry follows settings.PASSWORD_RESET_TIMEOUT (24 hours by default)."""

    key_salt = 'listings.tokens.EmailVerificationTokenGenerator'

    def _make_hash_value(self, user, timestamp):
        return f'{user.pk}{user.email}{user.campus_verified}{timestamp}'


email_verification_token = EmailVerificationTokenGenerator()
