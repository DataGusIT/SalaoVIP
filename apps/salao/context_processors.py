from .models import ConfiguracaoSalao


def salao(request):
    return {"salao": ConfiguracaoSalao.atual()}
