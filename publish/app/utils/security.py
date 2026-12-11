"""注册登录相关的参数校验与工具函数"""
import random
import re
import string


def is_valid_email(email: str) -> bool:
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email or ""))


def is_valid_student_id(sid: str) -> bool:
    # 学号：6-20 位字母或数字
    return bool(re.match(r"^[A-Za-z0-9]{6,20}$", sid or ""))


def is_valid_password(pwd: str) -> bool:
    return bool(pwd) and 6 <= len(pwd) <= 64


def generate_code(length: int = 6) -> str:
    """生成数字验证码"""
    return "".join(random.choices(string.digits, k=length))
