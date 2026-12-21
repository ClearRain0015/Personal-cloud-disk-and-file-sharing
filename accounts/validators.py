from string import ascii_lowercase, ascii_uppercase, digits

from django.core.exceptions import ValidationError


class PasswordCompositionValidator:
    groups = (ascii_uppercase, ascii_lowercase, digits, "@_-!/")

    def validate(self, password, user=None):
        characters = set(password)
        if characters.difference(*self.groups) or any(characters.isdisjoint(group) for group in self.groups):
            raise ValidationError(self.get_help_text(), code="invalid_password_composition")

    def get_help_text(self):
        return "密码只能使用英文大写字母、小写字母、数字和特殊符号（@、_、-、!、/），每类至少一个。"
