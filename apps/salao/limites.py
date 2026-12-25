"""Limite de tentativas por janela de tempo, guardado no cache."""

import hashlib
from functools import wraps

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import render


def ip_do_visitante(request):
    """IP real, confiando só nos proxies declarados em PROXIES_CONFIAVEIS."""
    n = settings.PROXIES_CONFIAVEIS
    if n > 0:
        cadeia = [p.strip() for p in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if p.strip()]
        if len(cadeia) >= n:
            return cadeia[-n]
    return request.META.get("REMOTE_ADDR", "")


def _chave(escopo, identificador):
    resumo = hashlib.sha256(str(identificador).lower().encode()).hexdigest()[:32]
    return f"limite:{escopo}:{resumo}"


def excedeu(escopo, identificador, maximo):
    return settings.LIMITES_ATIVOS and cache.get(_chave(escopo, identificador), 0) >= maximo


def registrar(escopo, identificador, segundos):
    chave = _chave(escopo, identificador)
    if not cache.add(chave, 1, segundos):
        try:
            cache.incr(chave)
        except ValueError:  # expirou entre o add e o incr
            cache.set(chave, 1, segundos)


def limpar(escopo, identificador):
    cache.delete(_chave(escopo, identificador))


def limitar(escopo, maximo, segundos, metodos=("POST",), json=False):
    """Decorator: responde 429 quando o mesmo IP passa do limite."""

    def decorador(view):
        @wraps(view)
        def interna(request, *args, **kwargs):
            if request.method in metodos:
                ip = ip_do_visitante(request)
                if excedeu(escopo, ip, maximo):
                    msg = "Muitas tentativas seguidas. Aguarde alguns minutos e tente de novo."
                    if json:
                        return JsonResponse({"erro": msg}, status=429)
                    contexto = {"codigo": 429, "titulo": "Calma lá", "mensagem": msg}
                    return render(request, "erro.html", contexto, status=429)
                registrar(escopo, ip, segundos)
            return view(request, *args, **kwargs)

        return interna

    return decorador
