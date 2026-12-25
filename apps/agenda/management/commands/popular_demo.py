import random
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import get_random_string

from apps.agenda.disponibilidade import AgendaPeriodo
from apps.agenda.models import Agendamento, Avaliacao, HorarioTrabalho, Servico
from apps.contas.models import User

EQUIPE = [
    ("tony_barber", "Tony", "Navalha", "Barba e degradê",
     [("Barba Terapia", 45, 40), ("Corte Degradê", 50, 45), ("Acabamento", 20, 15)]),
    ("ana_color", "Ana", "Colorista", "Coloração e química",
     [("Progressiva", 120, 90), ("Platinado", 180, 120), ("Hidratação", 60, 40)]),
    ("marcos_style", "Marcos", "Style", "Corte social",
     [("Corte Social", 60, 50), ("Degradê Navalhado", 55, 50), ("Sobrancelha", 15, 10)]),
    ("julia_v", "Julia", "Visagista", "Visagismo",
     [("Consultoria + Corte", 90, 60), ("Corte Infantil", 45, 30)]),
    ("sofia_braids", "Sofia", "Penteados", "Tranças e penteados",
     [("Tranças Box Braids", 150, 120), ("Finalização", 20, 15)]),
]  # fmt: skip
CLIENTES = [
    "Bruno Teixeira", "Carla Menezes", "Danilo Prado", "Elisa Furtado", "Fábio Nogueira", "Gabriela Sales",
    "Heitor Campos", "Isabela Rocha", "João Vitor Lima", "Karina Dias", "Leandro Pires", "Marina Couto",
    "Nathan Barros", "Olívia Reis", "Paulo Sérgio Matos", "Renata Alves", "Sérgio Luz", "Tatiane Freire",
]  # fmt: skip


class Command(BaseCommand):
    help = "Cria equipe, clientes e movimento fictícios para testar o sistema. Só roda em desenvolvimento."

    def add_arguments(self, parser):
        parser.add_argument("--senha", help="Senha das contas de demonstração (padrão: aleatória).")

    @transaction.atomic
    def handle(self, *args, senha, **options):
        if not settings.DEBUG:
            raise CommandError("Dados fictícios só podem ser criados com DEBUG ligado.")
        senha = senha or get_random_string(14)
        sorteio = random.Random(7)
        hoje = timezone.localdate()
        agora = timezone.now()

        equipe = []
        for username, nome, sobrenome, especialidade, catalogo in EQUIPE:
            prof, novo = User.objects.get_or_create(
                username=username,
                defaults={"first_name": nome, "last_name": sobrenome, "tipo": User.CABELEIREIRO,
                          "email": f"{username}@example.com", "telefone": "(11) 99999-8888"},
            )  # fmt: skip
            if novo:
                prof.set_password(senha)
            prof.especialidade = prof.especialidade or especialidade
            prof.save()
            HorarioTrabalho.garantir(prof)
            for s_nome, preco, minutos in catalogo:
                Servico.objects.get_or_create(
                    profissional=prof, nome=s_nome, defaults={"preco": preco, "duracao_minutos": minutos}
                )
            equipe.append(prof)

        clientes = []
        for i, nome in enumerate(CLIENTES):
            primeiro, _, resto = nome.partition(" ")
            cliente, novo = User.objects.get_or_create(
                username=f"demo_cliente_{i}",
                defaults={"first_name": primeiro, "last_name": resto, "telefone": f"(11) 98{i:03d}-10{i:02d}",
                          "email": f"cliente{i}@example.com"},
            )  # fmt: skip
            if novo:
                cliente.set_password(senha)
                cliente.save()
            clientes.append(cliente)
        if Agendamento.objects.filter(cliente__in=clientes).exists():
            self.stdout.write("O movimento de demonstração já existe. Equipe e serviços conferidos.")
            return

        # Alguns clientes param de vir há semanas, para alimentar o "chamar de volta".
        sumidos = set(clientes[:4])
        novos = []
        for n in range(-75, 8):
            dia = hoje + timedelta(days=n)
            agenda = AgendaPeriodo.carregar([p.pk for p in equipe], dia, dia)
            for prof in equipe:
                servicos = list(prof.servicos.filter(ativo=True))
                for inicio, fim in agenda.turnos(prof.pk, dia):
                    momento = inicio
                    while momento < fim:
                        servico = sorteio.choice(servicos)
                        termino = momento + timedelta(minutes=servico.duracao_minutos)
                        ocupado = any(momento < f and termino > i for i, f in agenda.ocupados[prof.pk])
                        if termino > fim:
                            break
                        if sorteio.random() < (0.55 if n <= 0 else 0.3) and not ocupado:
                            cliente = sorteio.choice([c for c in clientes if c not in sumidos or n < -45])
                            passou = termino < agora
                            status = Agendamento.AGENDADO
                            if passou:
                                status = sorteio.choices(
                                    [Agendamento.CONCLUIDO, Agendamento.NAO_COMPARECEU, Agendamento.CANCELADO],
                                    [88, 6, 6],
                                )[0]
                            novos.append(Agendamento(
                                cliente=cliente, profissional=prof, servico=servico, servico_nome=servico.nome,
                                preco=servico.preco, data_hora_inicio=momento, data_hora_fim=termino, status=status,
                            ))  # fmt: skip
                        momento = termino + timedelta(minutes=(-termino.minute) % 15)
        criados = Agendamento.objects.bulk_create(novos)
        frases = ["Atendimento impecável.", "Pontual e caprichoso.", "Ficou melhor do que eu esperava.", "", "", ""]
        Avaliacao.objects.bulk_create(
            Avaliacao(agendamento=a, nota=sorteio.choices([5, 4, 3], [70, 25, 5])[0], comentario=sorteio.choice(frases))
            for a in criados
            if a.status == Agendamento.CONCLUIDO and sorteio.random() < 0.35
        )
        self.stdout.write(self.style.SUCCESS(f"{len(criados)} atendimentos de demonstração criados."))
        self.stdout.write(f"Senha das contas novas: {senha}")
