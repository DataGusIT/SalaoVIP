#!/usr/bin/env bash
# Build do Render. Não cria dados fictícios nem contas com senha padrão.
set -o errexit -o nounset -o pipefail

export DJANGO_SETTINGS_MODULE="${DJANGO_SETTINGS_MODULE:-config.settings.production}"

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py createcachetable
python manage.py garantir_gestor
python manage.py auditar_senhas
