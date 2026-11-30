#!/usr/bin/env bash
# Construcción en Render (tarea B-6): Build Command = ./build.sh
# Se detiene en el primer comando que falle, para no publicar una versión rota.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate
