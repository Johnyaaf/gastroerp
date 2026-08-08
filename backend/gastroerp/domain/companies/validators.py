"""
Validación de RUT chileno (dígito verificador módulo 11), requerida por
04_MODULE_01_SPEC.md §D.2 para la pantalla de Gestión de Empresa.
"""


def compute_check_digit(number: int) -> str:
    """Público (además de usarse internamente) para poder generar RUTs
    válidos en fixtures de test sin duplicar el algoritmo módulo 11."""
    total = 0
    factor = 2
    for digit in reversed(str(number)):
        total += int(digit) * factor
        factor = 2 if factor == 7 else factor + 1
    remainder = 11 - (total % 11)
    if remainder == 11:
        return "0"
    if remainder == 10:
        return "K"
    return str(remainder)


def is_valid_rut(rut: str) -> bool:
    cleaned = rut.replace(".", "").replace("-", "").strip().upper()
    if len(cleaned) < 2:
        return False
    number_part, check_digit = cleaned[:-1], cleaned[-1]
    if not number_part.isdigit():
        return False
    return compute_check_digit(int(number_part)) == check_digit
