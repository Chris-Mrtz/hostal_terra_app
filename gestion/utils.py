from datetime import date

def superposicion_de_fechas(inicio1: date, fin1: date, inicio2: date, fin2: date) -> bool:
    """True si [inicio1, fin1) y [inicio2, fin2) comparten al menos una noche."""
    if inicio1 > fin1 or inicio2 > fin2:
        raise ValueError('Las fechas de inicio no pueden ser mayores a las fechas de fin.')

    # Intervalos semiabiertos [inicio, fin): el día de salida queda libre (igual que Reserva).
    return inicio1 < fin2 and fin1 > inicio2
