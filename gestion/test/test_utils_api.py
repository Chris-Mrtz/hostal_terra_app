import pytest
from datetime import date
from rest_framework.test import APIClient
from django.contrib.auth import get_user_model
# Ajusta estas importaciones a las rutas de tu proyecto
from gestion.models import Habitacion, Reserva, Huesped, EstadoReserva

User = get_user_model()

@pytest.fixture
def base_reserva_ocupada(db):
    """
    Crea el escenario base: Una habitación con una reserva existente.
    Reserva activa desde el 10 hasta el 15 del mes.
    """
    usuario = User.objects.create_user(username="recepcion")
    
    habitacion = Habitacion.objects.create(
        numero="101", tipo_habitacion="DOBLE", capacidad_plazas=2, 
        precio_noche=50000, disponible=True
    )
    
    # Creamos un huésped mínimo (ajusta los campos requeridos según tu modelo)
    huesped = Huesped.objects.create(nombres="Juan", apellidos="Perez", email="juan@test.com",
        nacionalidad="Chilena", consentimiento_ley=True)
    
    # Bloqueamos la habitación del 10 de Junio al 15 de Junio
    Reserva.objects.create(
        habitacion=habitacion,
        huesped=huesped,
        fecha_inicio=date(2026, 6, 10),
        fecha_fin=date(2026, 6, 15),
        estado_reserva=EstadoReserva.CONFIRMADA, # Estado activo según tu API
        cantidad_huespedes=2,
        usuario_crea=usuario
    )
    return usuario, habitacion


@pytest.mark.django_db
@pytest.mark.parametrize(
    "consulta_desde, consulta_hasta, deberia_estar_libre",
    [
        # --- CASOS VÁLIDOS (SIN CHOQUE) ---
        
        # 1. Termina justo el día que empieza la reserva (Check-out el 10)
        ("2026-06-05", "2026-06-10", True),
        
        # 2. Empieza justo el día que termina la reserva (Check-in el 15)
        ("2026-06-15", "2026-06-20", True),
        
        # --- CASOS INVÁLIDOS (HAY CHOQUE) ---
        
        # 3. Cruce al inicio (El nuevo check-out es el 11, choca 1 noche)
        ("2026-06-08", "2026-06-11", False),
        
        # 4. Cruce al final (El nuevo check-in es el 14, choca 1 noche)
        ("2026-06-14", "2026-06-17", False),
        
        # 5. Totalmente contenida (Intenta reservar del 11 al 13)
        ("2026-06-11", "2026-06-13", False),
        
        # 6. Envuelve a la reserva actual (Intenta reservar del 8 al 18)
        ("2026-06-08", "2026-06-18", False),
        
        # 7. Cruce exacto (Mismas fechas exactas)
        ("2026-06-10", "2026-06-15", False),
    ]
)
def test_endpoint_disponibilidad_cruces(base_reserva_ocupada, consulta_desde, consulta_hasta, deberia_estar_libre):
    """
    Verifica que DisponibilidadView responde correctamente ante todo tipo de cruces matemáticos.
    """
    usuario, habitacion = base_reserva_ocupada
    client = APIClient()
    client.force_authenticate(user=usuario)
    
    # Simulamos el llamado GET desde React
    url = f'/api/disponibilidad/?desde={consulta_desde}&hasta={consulta_hasta}&huespedes=1'
    response = client.get(url)
    
    assert response.status_code == 200
    
    # Buscamos el estado de nuestra habitación 101 en el JSON de respuesta
    datos_habitacion = next(
        (h for h in response.data['habitaciones'] if h['id'] == habitacion.id), 
        None
    )
    
    # Aserciones
    assert datos_habitacion is not None, "La habitación debe existir en el resultado"
    assert datos_habitacion['libre'] == deberia_estar_libre
    
    # Verificamos que el motivo de ocupación es correcto según la lógica de tu API
    if not deberia_estar_libre:
        assert "Ocupada" in datos_habitacion['motivo']
        assert "10-06" in datos_habitacion['motivo'] # Verifica el formato %d-%m