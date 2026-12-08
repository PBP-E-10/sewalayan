import uuid
from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError


def validate_phone_number(value):
    digits = value[1:] if value.startswith('+') else value
    if not digits.isdigit():
        raise ValidationError('Nomor telepon hanya boleh berisi angka (boleh diawali +).')
    if len(digits) < 8:
        raise ValidationError('Nomor telepon minimal 8 digit.')

class Profile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    bio = models.TextField(blank=True)
    phone_number = models.CharField(max_length=15, blank=True, validators=[validate_phone_number])
    profile_picture = models.ImageField(upload_to='profile_pics/', blank=True, null=True)
    location = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.user.username
