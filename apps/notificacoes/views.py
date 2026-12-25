from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST


@login_required
def listar(request):
    return render(request, "notificacoes/listar.html", {"notificacoes": request.user.notificacoes.all()[:50]})


@require_POST
@login_required
def marcar_lidas(request):
    request.user.notificacoes.filter(lida=False).update(lida=True)
    return redirect("notificacoes:listar")
