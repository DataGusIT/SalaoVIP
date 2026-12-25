from django.conf import settings


class CabecalhosSegurancaMiddleware:
    """Content-Security-Policy e Permissions-Policy em todas as respostas.

    Todo JS e CSS é servido por nós, então ``self`` basta. Atributos ``style``
    são liberados porque a grade da agenda posiciona os blocos com eles.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        img = " ".join(["'self'", "data:", "blob:", *settings.CSP_IMG_EXTRA])
        self.csp = "; ".join(
            [
                "default-src 'self'",
                "script-src 'self'",
                "style-src 'self'",
                "style-src-attr 'unsafe-inline'",
                f"img-src {img}",
                "font-src 'self'",
                "frame-src https://www.google.com",
                "object-src 'none'",
                "base-uri 'self'",
                "form-action 'self'",
                "frame-ancestors 'none'",
            ]
        )

    def __call__(self, request):
        resposta = self.get_response(request)
        resposta.headers.setdefault("Content-Security-Policy", self.csp)
        resposta.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
        if request.path.startswith(("/painel", "/conta")):
            resposta.headers.setdefault("Cache-Control", "private, no-store")
        return resposta
