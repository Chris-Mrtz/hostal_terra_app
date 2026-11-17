from datetime import date

def superposicion_de_fechas(inicio1: date, fin1: date, inicio2: date, fin2: date) -> bool: 
    if inicio1 > fin1 or inicio2 > fin2:
        raise ValueError('Las fechas de inicio no pueden ser mayores a las fechas de fin.')

    return max(inicio1, inicio2) <= min(inicio1, inicio2)