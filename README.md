# Salão VIP

Sistema de agendamento e gestão para barbearias e salões de beleza. O cliente reserva sozinho em horários que existem de verdade; a equipe acompanha agenda, clientes e faturamento em um painel.

[![Python](https://img.shields.io/badge/Python-3.12-3776AB)](https://www.python.org/)
[![Django](https://img.shields.io/badge/Django-5.2_LTS-092E20)](https://www.djangoproject.com/)
[![License](https://img.shields.io/badge/License-Proprietary-red.svg)](LICENSE)

## O que faz

**Cliente**
- Reserva em uma página: profissional, serviço, dia e hora. Só precisa de conta para confirmar.
- Remarca, cancela, repete e avalia atendimentos.
- Recebe confirmação e lembrete.

**Profissional**
- Agenda visual por dia ou semana; tocar em um espaço vazio marca um encaixe.
- Ficha técnica por cliente, visível só para quem atendeu.
- Expediente, pausas, férias, serviços e portfólio.

**Gestor**
- Agenda da equipe lado a lado, faturamento, ticket médio, ocupação e faltas.
- "Hora de chamar de volta": clientes que passaram do próprio ritmo de retorno, com mensagem pronta no WhatsApp.
- Equipe por convite, identidade do salão e regras de agendamento.

## Rodar localmente

```bash
python -m venv venv
venv\Scripts\activate            # Linux/macOS: source venv/bin/activate
pip install -r requirements/local.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py popular_demo     # opcional: dados fictícios
python manage.py runserver
```

Abra http://127.0.0.1:8000. O superusuário entra direto no painel do gestor.

## Estrutura

```
config/              Configurações por ambiente (local, test, production) e rotas
apps/
  salao/             Site público, dados do salão, segurança HTTP, limites, imagens
  contas/            Usuários, login, perfil, equipe e permissões
  agenda/            Serviços, expediente, reservas e relatórios
    disponibilidade.py   Cálculo de horários livres (fonte única)
    servicos.py          Reservar, remarcar, cancelar, concluir
    relatorios.py        Indicadores do painel
    views/               cliente, painel e cadastros
  notificacoes/      Avisos no sistema e por e-mail
templates/  static/  tests/  requirements/
```

As views só recebem e respondem; as regras ficam em `servicos.py` e `disponibilidade.py`. Os apps `contas` e `agenda` mantêm os rótulos `users` e `agendamento` da versão 1 para preservar as tabelas existentes.

## Testes e qualidade

```bash
python manage.py test
ruff check . && ruff format --check .
```

## Comandos

| Comando | Para que serve |
| --- | --- |
| `enviar_lembretes` | Avisa quem tem horário nas próximas 24 h. Agende de hora em hora. |
| `auditar_senhas` | Lista contas com as senhas padrão da v1; `--bloquear` as invalida. |
| `garantir_gestor` | Cria o primeiro gestor a partir de `SUPER_USER_*`. |
| `popular_demo` | Dados fictícios. Recusa rodar fora do desenvolvimento. |

## Deploy (Render e Supabase)

1. Defina as variáveis de produção listadas em `.env.example`.
2. Build: `./build.sh`
3. Start: `gunicorn config.wsgi:application`
4. Health check: `/healthz`
5. Crie um Cron Job de hora em hora: `DJANGO_SETTINGS_MODULE=config.settings.production python manage.py enviar_lembretes`

**Vindo da versão 1:** troque o comando de start (era `setup.wsgi`), faça backup do banco antes do primeiro deploy e rode `auditar_senhas --bloquear`, porque a v1 criava contas com senhas conhecidas.

## Telas da versão 1

| Página Inicial | Dashboard do Profissional | Gestão de Disponibilidade |
| :---: | :---: | :---: |
| <img alt="Página Inicial" src="https://github.com/user-attachments/assets/5c37d46d-a5a7-41fb-b744-e21ac5cfb29f" /> | <img alt="Dashboard do Profissional" src="https://github.com/user-attachments/assets/07a64213-19bb-4c48-a867-08290571a9b3" /> | <img alt="Gestão de Disponibilidade" src="https://github.com/user-attachments/assets/6956e4c1-eeec-4e60-afb3-9e690a7b0d8b" /> |
| **Perfil do Usuário** | **Agendamento para Clientes** | **Histórico de Visitas** |
| <img alt="Perfil do Usuário" src="https://github.com/user-attachments/assets/86288918-dc42-41ee-bd7c-2a312a090b78" /> | <img alt="Tela de Agendamento" src="https://github.com/user-attachments/assets/5ffea7cd-b9a6-4f2d-b612-9bb88e8e0f93" /> | <img alt="Histórico de Visitas" src="https://github.com/user-attachments/assets/bbc44a8a-d28e-4792-9d84-ad3302f550e2" /> |

## Suporte e Contato

-   **Email**: [g.moreno.souza05@gmail.com](mailto:g.moreno.souza05@gmail.com)
-   **LinkedIn**: [Gustavo Moreno](https://www.linkedin.com/in/gustavo-moreno-8a925b26a/)

## Licença

Este projeto está licenciado sob uma Licença Proprietária.

**Uso Restrito**: Este software é de propriedade exclusiva do autor. Uso comercial ou redistribuição requer autorização expressa.

---

<div align="center">
  Desenvolvido por Gustavo Moreno
  <br><br>
  <a href="https://www.linkedin.com/in/gustavo-moreno-8a925b26a/" target="_blank">
    <img src="https://cdn-icons-png.flaticon.com/512/174/174857.png" width="24" alt="LinkedIn"/>
  </a>
</div>
