#!/usr/bin/env bash
# Render/Railway build step (run from the repository root).
set -o errexit
pip install -r server/requirements.txt
python server/manage.py collectstatic --noinput
python server/manage.py migrate --noinput
