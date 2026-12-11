import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()

basedir = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get(
        "SECRET_KEY", "dev-secret-key-please-change-me-in-production-32b"
    )

    JWT_SECRET_KEY = os.environ.get(
        "JWT_SECRET_KEY", "dev-jwt-key-please-change-me-in-production-32b"
    )

    # MySQL 连接串（需先创建 campus_book_db 数据库）
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        "mysql+pymysql://root:yourpassword@127.0.0.1:3306/campus_book_db?charset=utf8mb4",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # 局域网多人同时读写时，SQLite 给写锁更长的等待时间，避免偶发 "database is locked"
    SQLALCHEMY_ENGINE_OPTIONS = (
        {"connect_args": {"timeout": 20}}
        if SQLALCHEMY_DATABASE_URI.startswith("sqlite")
        else {}
    )

    # 令牌有效期
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=2)      # 登录态默认2小时
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=7)       # 刷新令牌7天

    # 登录异常保护：连续失败次数上限与锁定时间
    MAX_FAILED_LOGINS = 5
    LOCK_MINUTES = 15

    # 开发模式：注册/找回时把验证码直接返回给前端方便联调（生产应改为邮件发送）
    DEV_RETURN_CODE = True
