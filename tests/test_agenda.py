from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.agenda import relatorios, servicos
from apps.agenda.disponibilidade import horarios_livres
from apps.agenda.models import Agendamento, Bloqueio, HorarioTrabalho
from apps.agenda.servicos import RegraAgenda
from apps.salao.models import ConfiguracaoSalao

from .base import CasoBase


class DisponibilidadeTests(CasoBase):
    def livres(self, **kw):
        return [
            timezone.localtime(h).strftime("%H:%M")
            for h in horarios_livres(self.prof, self.corte, self.dia, **kw)[self.dia]
        ]

    def test_respeita_expediente_e_pausa(self):
        livres = self.livres()
        self.assertEqual(livres[0], "09:00")
        self.assertIn("11:00", livres)
        self.assertNotIn("11:30", livres)  # terminaria 12:15, dentro da pausa
        self.assertNotIn("12:00", livres)
        self.assertIn("13:00", livres)
        self.assertEqual(livres[-1], "17:00")

    def test_encosta_no_fim_do_atendimento_anterior(self):
        self.criar(self.em(9))
        livres = self.livres()
        self.assertNotIn("09:30", livres)
        self.assertEqual(livres[0], "09:45")

    def test_cancelado_e_falta_liberam_o_horario(self):
        self.criar(self.em(9), status=Agendamento.CANCELADO)
        self.criar(self.em(10), status=Agendamento.NAO_COMPARECEU)
        self.assertIn("09:00", self.livres())
        self.assertIn("10:00", self.livres())

    def test_folga_e_bloqueios(self):
        Bloqueio.objects.create(profissional=self.prof, inicio=self.em(9), fim=self.em(11))
        Bloqueio.objects.create(profissional=None, inicio=self.em(13), fim=self.em(16))
        self.assertEqual(self.livres()[0], "11:00")
        self.assertNotIn("13:00", self.livres())
        HorarioTrabalho.objects.filter(profissional=self.prof).update(folga=True)
        self.assertEqual(self.livres(), [])

    def test_bloqueio_de_outro_profissional_nao_interfere(self):
        Bloqueio.objects.create(profissional=self.outro_prof, inicio=self.em(0), fim=self.em(23))
        self.assertEqual(self.livres()[0], "09:00")

    def test_janela_e_antecedencia(self):
        regras = ConfiguracaoSalao.atual()
        regras.janela_dias = 1
        regras.save()
        longe = timezone.localdate() + timedelta(days=2)
        self.assertEqual(horarios_livres(self.prof, self.corte, longe)[longe], [])
        regras.janela_dias, regras.antecedencia_minutos = 60, 60 * 24 * 7
        regras.save()
        minimo = timezone.now() + timedelta(days=7)
        for hs in horarios_livres(self.prof, self.corte, timezone.localdate(), dias=10).values():
            self.assertTrue(all(h >= minimo for h in hs))


class ReservaTests(CasoBase):
    def agendar(self, inicio, **kw):
        return servicos.agendar(**{"cliente": self.cliente, "servico": self.corte, "inicio": inicio, **kw})

    def test_congela_preco_e_nome_e_avisa_os_dois(self):
        with self.captureOnCommitCallbacks(execute=True):
            ag = self.agendar(self.em(9))
        self.corte.preco, self.corte.nome = 80, "Outro"
        self.corte.save()
        ag.refresh_from_db()
        self.assertEqual((ag.preco, ag.servico_nome), (Decimal("50"), "Corte"))
        self.assertEqual(ag.data_hora_fim, self.em(9, 45))
        self.assertEqual(self.prof.notificacoes.count(), 1)
        self.assertEqual({m.to[0] for m in mail.outbox}, {"tony@x.com", "bia@x.com"})
        # O aviso sai no horário de Brasília, não em UTC.
        self.assertIn("às 09:00", self.prof.notificacoes.get().mensagem)

    def test_recusa_sobreposicao(self):
        self.agendar(self.em(9))
        for hora in ((9, 0), (9, 30)):
            with self.assertRaises(RegraAgenda):
                self.agendar(self.em(*hora), cliente=self.outro_cliente)

    def test_recusa_fora_da_grade_passado_e_expediente(self):
        for inicio in (self.em(9, 7), self.em(20), timezone.now() - timedelta(days=1)):
            with self.assertRaises(RegraAgenda):
                self.agendar(inicio)

    def test_cliente_nao_fica_em_dois_lugares(self):
        self.agendar(self.em(9))
        with self.assertRaises(RegraAgenda):
            self.agendar(self.em(9), servico=self.tinta)

    def test_limite_de_reservas(self):
        regras = ConfiguracaoSalao.atual()
        regras.max_reservas_cliente = 1
        regras.save()
        self.agendar(self.em(9))
        with self.assertRaises(RegraAgenda):
            self.agendar(self.em(15))

    def test_equipe_encaixa_fora_do_expediente_mas_nao_sobrepoe(self):
        self.agendar(self.em(19, 10), por=self.prof)
        with self.assertRaises(RegraAgenda):
            self.agendar(self.em(19, 30), por=self.gestor, cliente=self.outro_cliente)

    def test_servico_ou_profissional_inativo(self):
        self.prof.is_active = False
        self.prof.save()
        self.corte.refresh_from_db()
        with self.assertRaises(RegraAgenda):
            self.agendar(self.em(9))

    def test_cancelar_respeita_prazo_so_para_o_cliente(self):
        ag = self.criar(timezone.now() + timedelta(hours=1))
        with self.assertRaises(RegraAgenda):
            servicos.cancelar(ag, por=self.cliente)
        ag = servicos.cancelar(ag, por=self.prof)
        self.assertEqual((ag.status, ag.cancelado_por), (Agendamento.CANCELADO, self.prof))
        with self.assertRaises(RegraAgenda):
            servicos.cancelar(ag, por=self.prof)

    def test_remarcar_pode_sobrepor_a_si_mesmo(self):
        ag = self.agendar(self.em(9))
        ag = servicos.remarcar(ag, self.em(9, 30), por=self.cliente)
        self.assertEqual(ag.data_hora_fim, self.em(10, 15))

    def test_concluir_e_falta_dependem_da_data(self):
        futuro = self.agendar(self.em(9))
        with self.assertRaises(RegraAgenda):
            servicos.concluir(futuro)
        with self.assertRaises(RegraAgenda):
            servicos.marcar_falta(futuro)
        passado = self.criar(timezone.now() - timedelta(hours=2))
        self.assertEqual(servicos.concluir(passado, preco=Decimal("65")).preco, Decimal("65"))

    def test_lembrete_sai_uma_vez(self):
        self.criar(timezone.now() + timedelta(hours=5))
        self.criar(timezone.now() + timedelta(hours=40))
        self.assertEqual(servicos.enviar_lembretes(), 1)
        self.assertEqual(servicos.enviar_lembretes(), 0)

    def test_admin_tambem_recusa_conflito(self):
        self.criar(self.em(9))
        novo = Agendamento(cliente=self.outro_cliente, profissional=self.prof, servico=self.corte,
                           data_hora_inicio=self.em(9, 15))  # fmt: skip
        with self.assertRaises(ValidationError):
            novo.full_clean()


class RelatorioTests(CasoBase):
    def concluido(self, dias_atras, **kw):
        return self.criar(timezone.now() - timedelta(days=dias_atras), status=Agendamento.CONCLUIDO, **kw)

    def test_resumo_compara_com_periodo_anterior(self):
        self.concluido(1)
        self.concluido(2)
        self.concluido(8)
        self.criar(timezone.now() - timedelta(days=3), status=Agendamento.NAO_COMPARECEU)
        r = relatorios.resumo(Agendamento.objects.all(), relatorios.Periodo.ultimos(7))
        self.assertEqual((r["faturamento"], r["concluidos"], r["ticket"], r["taxa_falta"]), (100, 2, 50, 33))
        self.assertEqual(r["variacao"]["faturamento"], 100)

    def test_serie_soma_o_total_do_periodo(self):
        for d in (0, 5, 60):
            self.concluido(d)
        for dias in (7, 30, 90):
            periodo = relatorios.Periodo.ultimos(dias)
            pontos = relatorios.serie_faturamento(Agendamento.objects.all(), periodo)
            total = relatorios.resumo(Agendamento.objects.all(), periodo)["faturamento"]
            self.assertEqual(sum(p["total"] for p in pontos), total)
            self.assertEqual((pontos[0]["de"], pontos[-1]["ate"]), (periodo.de, periodo.ate))

    def test_ocupacao(self):
        self.criar(self.em(9))  # 45 min de 8 h
        periodo = relatorios.Periodo(self.dia, self.dia)
        self.assertEqual(relatorios.ocupacao([self.prof.pk], periodo), {self.prof.pk: 9})

    def test_chama_quem_passou_do_proprio_ritmo(self):
        for d in (50, 35, 20):  # vinha a cada 15 dias
            self.concluido(d)
        for d in (80, 20):  # vem a cada 60: ainda está no prazo
            self.concluido(d, cliente=self.outro_cliente)
        achados = relatorios.clientes_para_chamar(Agendamento.objects.all())
        self.assertEqual([a["cliente"] for a in achados], [self.cliente.pk])
        self.criar(self.em(9))
        self.assertEqual(relatorios.clientes_para_chamar(Agendamento.objects.all()), [])
