def normalize_cpf(value: str) -> str:
    return "".join(char for char in value if char.isdigit())


def is_valid_cpf(cpf: str) -> bool:
    if len(cpf) != 11 or not cpf.isdigit() or len(set(cpf)) == 1:
        return False
    digits = [int(char) for char in cpf]
    for position in (9, 10):
        total = sum(digits[i] * (position + 1 - i) for i in range(position))
        check_digit = (total * 10) % 11 % 10
        if digits[position] != check_digit:
            return False
    return True


def mask_cpf(cpf: str) -> str:
    return f"***.{cpf[3:6]}.{cpf[6:9]}-**"
