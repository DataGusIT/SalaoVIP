from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as BaseUserManager
from django.db import models
from django.db.models import Avg, Count, Prefetch, Q


class UserQuerySet(models.QuerySet):
    def profissionais(self):
        return self.filter(tipo=User.CABELEIREIRO, is_active=True)

    def clientes(self):
        return self.filter(tipo=User.CLIENTE, is_superuser=False)

    def vitrine(self):
        """Profissionais prontos para aparecer no site, sem consultas N+1."""
        from apps.agenda.models import Servico

        return (
            self.profissionais()
            .filter(servicos__ativo=True)
            .annotate(
                media=Avg("agendamentos_profissional__avaliacao__nota"),
                total_avaliacoes=Count("agendamentos_profissional__avaliacao", distinct=True),
            )
            .prefetch_related(
                "portfolio",
                Prefetch("servicos", Servico.objects.filter(ativo=True).order_by("nome"), to_attr="servicos_ativos"),
            )
            .order_by("first_name", "username")
        )

    def buscar(self, termo):
        condicao = Q()
        for parte in termo.split():
            condicao &= (
                Q(first_name__icontains=parte)
                | Q(last_name__icontains=parte)
                | Q(telefone__icontains=parte)
                | Q(email__icontains=parte)
                | Q(username__icontains=parte)
            )
        return self.filter(condicao)


class UserManager(BaseUserManager.from_queryset(UserQuerySet)):
    use_in_migrations = False


class User(AbstractUser):
    CLIENTE, CABELEIREIRO, ADMIN = "CLIENTE", "CABELEIREIRO", "ADMIN"
    TYPE_CHOICES = (
        (CLIENTE, "Cliente"),
        (CABELEIREIRO, "Profissional"),
        (ADMIN, "Gestor"),
    )

    tipo = models.CharField(max_length=15, choices=TYPE_CHOICES, default=CLIENTE, db_index=True)
    telefone = models.CharField(max_length=20, blank=True, null=True)
    foto = models.ImageField(upload_to="usuarios/", blank=True, null=True)
    especialidade = models.CharField(max_length=60, blank=True)
    bio = models.TextField("sobre", max_length=500, blank=True)

    objects = UserManager()

    class Meta(AbstractUser.Meta):
        verbose_name = "usuário"
        verbose_name_plural = "usuários"

    def __str__(self):
        return self.nome_exibicao

    @property
    def nome_exibicao(self):
        return self.get_full_name() or self.username

    @property
    def primeiro_nome(self):
        return self.first_name or self.username

    @property
    def eh_gestor(self):
        return self.is_superuser or self.tipo == self.ADMIN

    @property
    def eh_profissional(self):
        return self.tipo == self.CABELEIREIRO

    @property
    def eh_equipe(self):
        return self.eh_gestor or self.eh_profissional
