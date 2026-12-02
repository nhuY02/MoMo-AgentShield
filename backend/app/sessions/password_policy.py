import unicodedata

PASSWORD_POLICY_MESSAGE = (
    "Mật khẩu phải có ít nhất 8 ký tự, gồm ít nhất 1 chữ hoa, 1 chữ thường, "
    "1 chữ số và 1 ký tự đặc biệt (không tính khoảng trắng)."
)


def meets_password_policy(value: str) -> bool:
    categories = {unicodedata.category(char) for char in value}
    return (
        len(value) >= 8
        and {"Lu", "Ll", "Nd"}.issubset(categories)
        and any(category.startswith(("P", "S")) for category in categories)
    )
