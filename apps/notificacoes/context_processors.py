from django.utils.functional import SimpleLazyObject


def contador_notificacoes(request):
    usuario = getattr(request, "user", None)
    if usuario is None or not usuario.is_authenticated:
        return {"notificacoes_nao_lidas": 0}
    return {"notificacoes_nao_lidas": SimpleLazyObject(lambda: usuario.notificacoes.filter(lida=False).count())}
