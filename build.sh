#!/usr/bin/env bash
set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py createcachetable
python manage.py createsuperuser --no-input || echo "El superusuario ya existe, se omite."

# Datos de demostración (ver gestion/management/commands/cargar_demo.py). No hacen nada si las variables no existen:
#   CARGAR_DEMO=1   -> crea habitaciones, huéspedes, reservas, pagos y consumos de ejemplo (si ya existen, no duplica).
#   ELIMINAR_DEMO=1 -> borra solo esos datos de ejemplo. Si están las dos, los recrea desde cero.
if [ "${ELIMINAR_DEMO:-0}" = "1" ]; then
  python manage.py cargar_demo --eliminar --si || echo "No se pudieron eliminar los datos de demostración (revise el log)."
fi
if [ "${CARGAR_DEMO:-0}" = "1" ]; then
  python manage.py cargar_demo || echo "No se pudieron cargar los datos de demostración (revise el log)."
fi

