# gestion/test/test_utils.py
import pytest
from datetime import date
from gestion.utils import superposicion_de_fechas

@pytest.mark.parametrize(
    "s1, e1, s2, e2, expected_result",
    [
        # 1. Sin cruce: Rango 1 termina antes de que empiece el Rango 2
        (date(2026, 1, 1), date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 10), False),
        
        # 2. Sin cruce: Rango 1 empieza después de que termina el Rango 2
        (date(2026, 2, 1), date(2026, 2, 5), date(2026, 1, 1), date(2026, 1, 15), False),
        
        # 3. Cruce parcial: Rango 1 se solapa con el inicio del Rango 2
        (date(2026, 1, 1), date(2026, 1, 5), date(2026, 1, 4), date(2026, 1, 8), True),
        
        # 4. Contención total: Rango 2 está completamente dentro del Rango 1
        (date(2026, 1, 1), date(2026, 1, 10), date(2026, 1, 3), date(2026, 1, 7), True),
        
        # 5. Bordes exactos: check-out el día 5 y check-in el día 5 no chocan ([inicio, fin))
        (date(2026, 1, 1), date(2026, 1, 5), date(2026, 1, 5), date(2026, 1, 10), False),
        
        # 6. Rangos idénticos
        (date(2026, 1, 1), date(2026, 1, 5), date(2026, 1, 1), date(2026, 1, 5), True),
    ]
)
def test_is_date_overlap_valid_ranges(s1, e1, s2, e2, expected_result):
    """Prueba los cruces válidos evaluando booleanos."""
    assert superposicion_de_fechas(s1, e1, s2, e2) == expected_result


def test_is_date_overlap_raises_value_error():
    """Prueba que lance una excepción si las fechas son lógicamente incorrectas."""
    with pytest.raises(ValueError, match="Las fechas de inicio no pueden ser mayores"):
        # Fecha de fin es menor a fecha de inicio en el primer rango
        superposicion_de_fechas(date(2026, 1, 10), date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 5))