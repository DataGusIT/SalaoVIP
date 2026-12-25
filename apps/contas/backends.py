from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailOuUsuarioBackend(ModelBackend):
    """Aceita e-mail ou nome de usuário no login."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username and password and "@" in username:
            User = get_user_model()
            candidatos = list(User.objects.filter(email__iexact=username.strip())[:2])
            # E-mails repetidos (possíveis na v1) são ambíguos: exige o usuário.
            if len(candidatos) == 1:
                username = candidatos[0].username
        return super().authenticate(request, username=username, password=password, **kwargs)
