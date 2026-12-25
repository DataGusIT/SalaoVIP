from django.db import migrations


def preencher(apps, schema_editor):
    """Congela nome e preço do serviço nos atendimentos criados antes da v2."""
    Agendamento = apps.get_model("agendamento", "Agendamento")
    pendentes = Agendamento.objects.filter(preco=None).exclude(servico=None).select_related("servico")
    lote = []
    for ag in pendentes.iterator(chunk_size=500):
        ag.servico_nome, ag.preco = ag.servico.nome, ag.servico.preco
        lote.append(ag)
        if len(lote) == 500:
            Agendamento.objects.bulk_update(lote, ["servico_nome", "preco"])
            lote = []
    Agendamento.objects.bulk_update(lote, ["servico_nome", "preco"])
    Agendamento.objects.filter(servico_nome="").update(servico_nome="Serviço removido")


class Migration(migrations.Migration):
    dependencies = [("agendamento", "0003_historico_bloqueio_avaliacao")]
    operations = [migrations.RunPython(preencher, migrations.RunPython.noop)]
