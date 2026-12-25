import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.agenda.models import Agendamento, Avaliacao, Bloqueio, HorarioTrabalho, Portfolio, Servico
from apps.contas.models import User

from .base import CasoBase


def foto(formato="JPEG", nome="foto.jpg"):
    buf = io.BytesIO()
    exif = Image.Exif()
    exif[0x010E] = "local secreto"
    Image.new("RGB", (2000, 1000), "red").save(buf, formato, **({"exif": exif} if formato == "JPEG" else {}))
    return SimpleUploadedFile(nome, buf.getvalue(), "image/jpeg")


class PaginasTests(CasoBase):
    """Toda página abre para quem pode e se fecha para quem não pode."""

    def setUp(self):
        super().setUp()
        self.ag = self.criar(self.em(9), observacao="<script>alert(1)</script>", anotacoes="máquina 2")
        feito = self.criar(timezone.now() - timezone.timedelta(days=2), status=Agendamento.CONCLUIDO)
        self.criar(timezone.now() - timezone.timedelta(days=1))
        Avaliacao.objects.create(agendamento=feito, nota=5, comentario="Ótimo")
        Bloqueio.objects.create(profissional=None, inicio=self.em(15), fim=self.em(16), motivo="Feriado")
        self.publicas = [
            reverse("salao:home"), reverse("salao:profissional", args=[self.prof.pk]), reverse("agenda:agendar"),
            reverse("contas:entrar"), reverse("contas:criar_conta"), reverse("contas:recuperar_senha"),
        ]  # fmt: skip
        self.do_cliente = [
            reverse("contas:inicio"), reverse("contas:perfil"), reverse("contas:trocar_senha"),
            reverse("notificacoes:listar"), reverse("agenda:remarcar", args=[self.ag.pk]),
        ]  # fmt: skip
        self.da_equipe = [
            reverse("agenda:painel"), reverse("agenda:painel") + "?periodo=90", reverse("agenda:agenda"),
            reverse("agenda:agenda") + f"?modo=semana&data={self.dia}", reverse("agenda:encaixe"),
            reverse("agenda:encaixe") + f"?cliente={self.cliente.pk}&hora=09:15",
            reverse("agenda:atendimento", args=[self.ag.pk]), reverse("agenda:clientes") + "?q=bia",
            reverse("agenda:cliente", args=[self.cliente.pk]), reverse("agenda:buscar_clientes") + "?q=bi",
            reverse("agenda:servicos"), reverse("agenda:editar_servico", args=[self.corte.pk]),
            reverse("agenda:expediente"), reverse("agenda:portfolio"),
        ]  # fmt: skip
        self.do_gestor = [reverse("contas:equipe"), reverse("salao:configuracoes")]

    def conferir(self, urls, codigo):
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, codigo)

    def test_visitante(self):
        self.conferir(self.publicas, 200)
        self.conferir(self.do_cliente + self.da_equipe + self.do_gestor, 302)

    def test_cliente(self):
        self.client.force_login(self.cliente)
        self.conferir(self.do_cliente, 200)
        self.conferir(self.da_equipe + self.do_gestor, 403)

    def test_profissional(self):
        self.client.force_login(self.prof)
        self.conferir(self.da_equipe + [reverse("contas:perfil"), reverse("notificacoes:listar")], 200)
        self.conferir(self.do_gestor, 403)

    def test_gestor(self):
        self.client.force_login(self.gestor)
        self.conferir(self.da_equipe + self.do_gestor, 200)

    def test_gestor_sem_equipe_nao_quebra(self):
        User.objects.filter(tipo=User.CABELEIREIRO).update(is_active=False)
        self.client.force_login(self.gestor)
        self.conferir([reverse("agenda:painel"), reverse("contas:equipe")], 200)
        self.assertRedirects(self.client.get(reverse("agenda:agenda")), reverse("contas:equipe"))
        self.conferir([reverse("salao:home"), reverse("agenda:agendar")], 200)

    def test_profissional_nao_alcanca_dados_de_outro(self):
        self.client.force_login(self.outro_prof)
        self.conferir(
            [reverse("agenda:atendimento", args=[self.ag.pk]), reverse("agenda:cliente", args=[self.cliente.pk]),
             reverse("agenda:editar_servico", args=[self.corte.pk])], 404,
        )  # fmt: skip
        # Tentar trocar o profissional pela URL é ignorado.
        r = self.client.get(reverse("agenda:servicos") + f"?profissional={self.prof.pk}")
        self.assertEqual(r.context["prof"], self.outro_prof)
        for acao in ("concluir", "cancelar", "falta", "remarcar"):
            self.assertEqual(self.client.post(reverse("agenda:acao", args=[self.ag.pk, acao])).status_code, 404)

    def test_ficha_tecnica_e_so_de_quem_atende(self):
        url = reverse("agenda:atendimento", args=[self.ag.pk])
        self.client.force_login(self.prof)
        self.assertContains(self.client.get(url), "máquina 2")
        self.client.force_login(self.gestor)
        self.assertNotContains(self.client.get(url), "máquina 2")

    def test_recado_do_cliente_e_escapado(self):
        self.client.force_login(self.prof)
        r = self.client.get(reverse("agenda:atendimento", args=[self.ag.pk]))
        self.assertNotContains(r, "<script>alert(1)")

    def test_mudancas_so_por_post(self):
        self.client.force_login(self.prof)
        for url in (reverse("agenda:acao", args=[self.ag.pk, "cancelar"]), reverse("contas:sair")):
            self.assertEqual(self.client.get(url).status_code, 405)
        self.ag.refresh_from_db()
        self.assertEqual(self.ag.status, Agendamento.AGENDADO)

    def test_enderecos_antigos_continuam_valendo(self):
        r = self.client.get("/agendamento/novo/?prof=1")
        self.assertRedirects(r, "/agendar/?prof=1")

    def test_cabecalhos_e_saude(self):
        r = self.client.get("/")
        self.assertIn("script-src 'self'", r["Content-Security-Policy"])
        self.assertEqual(self.client.get("/healthz").content, b"ok")
        self.assertEqual(self.client.get("/nao-existe").status_code, 404)


class FluxosTests(CasoBase):
    def test_visitante_escolhe_cria_conta_e_confirma(self):
        dados = {"servico": self.corte.pk, "inicio": f"{self.dia}T09:00", "observacao": "Tesoura & navalha"}
        r = self.client.post(reverse("agenda:agendar"), dados)
        self.assertTrue(r.url.startswith(reverse("contas:entrar")))
        proximo = self.client.get(r.url).context["next"]
        r = self.client.post(
            reverse("contas:criar_conta"),
            {"first_name": "Nina", "last_name": "Sá", "email": "Nina@X.com", "telefone": "11987651234",
             "password1": "Cabelo-novo-26", "next": proximo, "tipo": "ADMIN", "is_superuser": "1"},
        )  # fmt: skip
        self.assertRedirects(r, proximo)
        nina = User.objects.get(email="nina@x.com")
        self.assertEqual((nina.tipo, nina.is_superuser, nina.telefone), (User.CLIENTE, False, "(11) 98765-1234"))
        self.assertContains(self.client.get(proximo), "Tesoura &amp; navalha")
        self.client.post(reverse("agenda:agendar"), dados)
        self.assertEqual(Agendamento.objects.get(cliente=nina).data_hora_inicio, self.em(9))

    def test_cadastro_recusa_senha_fraca_e_email_repetido(self):
        dados = {"first_name": "N", "last_name": "S", "telefone": "11987651234"}
        url = reverse("contas:criar_conta")
        r = self.client.post(url, {**dados, "email": "BIA@x.com", "password1": "12345678"})
        self.assertIn("email", r.context["form"].errors)
        self.assertIn("password1", r.context["form"].errors)

    def test_api_de_horarios(self):
        url = reverse("agenda:horarios")
        r = self.client.get(url, {"servico": self.corte.pk}).json()
        self.assertEqual(len(r["dias"]), 14)
        por_dia = {d["data"]: d["horarios"] for d in r["dias"]}
        self.assertIn("09:00", por_dia[str(self.dia)])
        for ruim in ({}, {"servico": "abc"}, {"servico": "999"}):
            self.assertEqual(self.client.get(url, ruim).status_code, 404)
        longe = self.client.get(url, {"servico": self.corte.pk, "a_partir": "2999-01-01"}).json()
        self.assertEqual(longe, {"dias": [], "proxima": None})

    def test_encaixe_cria_cliente_e_desfaz_se_recusado(self):
        self.client.force_login(self.prof)
        dados = {
            "nome": "Caio Melo",
            "telefone": "11 91234-5678",
            "servico": self.corte.pk,
            "data": str(self.dia),
            "hora": "10:10",
        }
        self.assertEqual(self.client.post(reverse("agenda:encaixe"), dados).status_code, 302)
        caio = User.objects.get(first_name="Caio")
        self.assertFalse(caio.has_usable_password())
        r = self.client.post(reverse("agenda:encaixe"), {**dados, "nome": "Duda"})
        self.assertContains(r, "Já existe um atendimento")
        self.assertFalse(User.objects.filter(first_name="Duda").exists())

    def test_acao_volta_para_a_origem_sem_sair_do_site(self):
        self.client.force_login(self.prof)
        for destino, esperado in (("/painel/agenda/", "/painel/agenda/"), ("https://mal.com/", None)):
            ag = self.criar(self.em(14))
            r = self.client.post(reverse("agenda:acao", args=[ag.pk, "cancelar"]), {"next": destino})
            self.assertEqual(r.url, esperado or reverse("agenda:atendimento", args=[ag.pk]))

    def test_expediente_valida_e_salva(self):
        self.client.force_login(self.prof)
        dias = list(HorarioTrabalho.objects.filter(profissional=self.prof))
        dados = {"acao": "expediente", "dias-TOTAL_FORMS": 7, "dias-INITIAL_FORMS": 7}
        for i, d in enumerate(dias):
            dados |= {f"dias-{i}-id": d.pk, f"dias-{i}-hora_inicio": "08:00", f"dias-{i}-hora_fim": "17:00"}
        url = reverse("agenda:expediente")
        self.assertEqual(self.client.post(url, dados).status_code, 302)
        self.assertEqual(self.client.post(url, {**dados, "dias-0-hora_fim": "07:00"}).status_code, 200)
        # Id de outro profissional é ignorado.
        alheio = HorarioTrabalho.objects.filter(profissional=self.outro_prof).first()
        self.client.post(url, {**dados, "dias-0-id": alheio.pk})
        alheio.refresh_from_db()
        self.assertEqual(alheio.hora_inicio.hour, 9)

    def test_bloqueio_do_salao_inteiro_e_so_do_gestor(self):
        dados = {"acao": "bloqueio", "de": str(self.dia), "ate": str(self.dia), "salao_todo": "on"}
        self.client.force_login(self.prof)
        self.client.post(reverse("agenda:expediente"), dados)
        self.assertEqual(Bloqueio.objects.get().profissional, self.prof)
        self.client.force_login(self.gestor)
        self.client.post(reverse("agenda:expediente"), dados)
        geral = Bloqueio.objects.get(profissional=None)
        self.client.force_login(self.prof)
        self.assertEqual(self.client.post(reverse("agenda:excluir_bloqueio", args=[geral.pk])).status_code, 404)

    def test_servico_com_historico_e_desativado(self):
        self.criar(self.em(9))
        self.client.force_login(self.prof)
        self.client.post(reverse("agenda:excluir_servico", args=[self.corte.pk]))
        self.assertFalse(Servico.objects.get(pk=self.corte.pk).ativo)

    def test_avaliar_uma_vez_so_o_proprio(self):
        ag = self.criar(timezone.now() - timezone.timedelta(days=1), status=Agendamento.CONCLUIDO)
        url = reverse("agenda:avaliar", args=[ag.pk])
        self.client.force_login(self.outro_cliente)
        self.assertEqual(self.client.post(url, {"nota": 1}).status_code, 404)
        self.client.force_login(self.cliente)
        for nota in (9, 5, 1):
            self.client.post(url, {"nota": nota})
        self.assertEqual(Avaliacao.objects.get().nota, 5)

    def test_convite_cria_senha_e_da_acesso(self):
        self.client.force_login(self.gestor)
        self.client.post(reverse("contas:equipe"), {"first_name": "Rui", "email": "rui@x.com"})
        convite = self.client.get(reverse("contas:equipe")).context["convite"]
        self.assertIsNone(self.client.get(reverse("contas:equipe")).context["convite"])
        self.client.logout()
        r = self.client.get(convite["link"], follow=True)
        senha = {"new_password1": "Tesoura-26-x", "new_password2": "Tesoura-26-x"}
        r = self.client.post(r.redirect_chain[-1][0], senha, follow=True)
        self.assertEqual(r.request["PATH_INFO"], reverse("agenda:painel"))

    def test_nao_desativa_profissional_com_agenda(self):
        ag = self.criar(self.em(9))
        self.client.force_login(self.gestor)
        url = reverse("contas:alternar_profissional", args=[self.prof.pk])
        self.client.post(url)
        self.assertTrue(User.objects.get(pk=self.prof.pk).is_active)
        ag.delete()
        self.client.post(url)
        self.assertFalse(User.objects.get(pk=self.prof.pk).is_active)


class SegurancaTests(CasoBase):
    def entrar(self, usuario, senha, **extra):
        return self.client.post(reverse("contas:entrar"), {"username": usuario, "password": senha, **extra})

    def test_login_por_email_ou_usuario(self):
        for nome in ("BIA@x.com", "bia"):
            self.assertEqual(self.entrar(nome, "Segredo-123").status_code, 302)
            self.client.logout()

    def test_login_nao_redireciona_para_fora(self):
        self.assertEqual(self.entrar("bia", "Segredo-123", next="https://mal.com").url, reverse("contas:inicio"))

    @override_settings(LIMITES_ATIVOS=True)
    def test_login_trava_apos_tentativas(self):
        for _ in range(5):
            self.assertEqual(self.entrar("bia", "errada").status_code, 200)
        self.assertEqual(self.entrar("bia", "Segredo-123").status_code, 429)
        self.assertEqual(self.entrar("leo", "Segredo-123").status_code, 302)

    def test_foto_e_reprocessada(self):
        self.client.force_login(self.prof)
        self.client.post(reverse("agenda:portfolio"), {"imagem": foto(), "descricao": "x"})
        img = Portfolio.objects.get().imagem
        self.assertTrue(img.name.endswith(".webp"))
        with Image.open(img) as aberta:
            self.assertEqual(aberta.size, (1600, 800))
            self.assertFalse(aberta.getexif())

    def test_arquivo_que_nao_e_foto_e_recusado(self):
        self.client.force_login(self.prof)
        falso = SimpleUploadedFile("x.jpg", b"<svg onload=alert(1)>", "image/jpeg")
        for arquivo in (falso, foto("GIF", "x.gif")):
            self.assertEqual(self.client.post(reverse("agenda:portfolio"), {"imagem": arquivo}).status_code, 200)
        self.assertFalse(Portfolio.objects.exists())

    def test_salvar_perfil_sem_foto_nova_mantem_a_atual(self):
        self.client.force_login(self.cliente)
        dados = {"first_name": "Bia", "telefone": "11987654321"}
        self.client.post(reverse("contas:perfil"), {**dados, "foto": foto()})
        antes = User.objects.get(pk=self.cliente.pk).foto.name
        self.client.post(reverse("contas:perfil"), {**dados, "tipo": "ADMIN"})
        depois = User.objects.get(pk=self.cliente.pk)
        self.assertEqual(depois.foto.name, antes)
        self.assertEqual(depois.tipo, User.CLIENTE)
