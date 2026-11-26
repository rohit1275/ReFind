web: gunicorn refind.wsgi:application --chdir server --bind 0.0.0.0:$PORT --workers 3 --timeout 60 --access-logfile -
release: python server/manage.py migrate --noinput
