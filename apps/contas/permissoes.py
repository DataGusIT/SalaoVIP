from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from .models import User


def _exigir(teste):
    def decorador(view):
        @wraps(view)
        @login_required
        def interna(request, *args, **kwargs):
            if not teste(request.user):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return interna

    return decorador


gestor_required = _exigir(lambda u: u.eh_gestor)
equipe_required = _exigir(lambda u: u.eh_equipe)


def profissional_em_foco(request):
    """De quem são os dados desta tela.

    O profissional só enxerga a si mesmo; o gestor escolhe com ``?profissional=``.
    """
    if not request.user.eh_gestor:
        return request.user
    equipe = User.objects.profissionais().order_by("first_name", "username")
    escolhido = request.GET.get("profissional", "")
    if escolhido.isdecimal():
        return equipe.filter(pk=escolhido).first()
    return equipe.first()


def com_profissional(view):
    """Entrega à view o profissional em foco como segundo argumento."""

    @wraps(view)
    @equipe_required
    def interna(request, *args, **kwargs):
        prof = profissional_em_foco(request)
        if prof is None:
            messages.info(request, "Adicione um profissional à equipe para continuar.")
            return redirect("contas:equipe")
        return view(request, prof, *args, **kwargs)

    return interna
