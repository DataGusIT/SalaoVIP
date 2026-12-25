from django.contrib import admin
from django.contrib.auth import admin as auth_admin

from .models import User


@admin.register(User)
class UserAdmin(auth_admin.UserAdmin):
    list_display = ["username", "nome_exibicao", "email", "tipo", "telefone", "is_active"]
    list_filter = ["tipo", "is_superuser", "is_active"]
    search_fields = ["username", "first_name", "last_name", "email", "telefone"]
    fieldsets = auth_admin.UserAdmin.fieldsets + (
        ("Salão", {"fields": ("tipo", "telefone", "foto", "especialidade", "bio")}),
    )
    add_fieldsets = auth_admin.UserAdmin.add_fieldsets + (
        ("Salão", {"fields": ("first_name", "last_name", "email", "tipo", "telefone")}),
    )
