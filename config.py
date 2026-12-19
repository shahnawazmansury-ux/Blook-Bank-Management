import os
from urllib.parse import quote_plus
from dotenv import load_dotenv

load_dotenv()

class Config:
    # MySQL connection — update host/user if needed
    MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "Shanu@758736")
    MYSQL_DB = os.getenv("MYSQL_DB", "bloodvault2.0")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))

    # URL-encode user & password so special chars (@, :, /, #, etc.) don't break the URI
    # Password "Shanu@758736" must become "Shanu%40758736"
    _user = quote_plus(MYSQL_USER)
    _password = quote_plus(MYSQL_PASSWORD)
    _db = quote_plus(MYSQL_DB)  # encodes the dot safely if needed

    # SQLAlchemy URI
    SQLALCHEMY_DATABASE_URI = (
        f"mysql+pymysql://{_user}:{_password}"
        f"@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DB}?charset=utf8mb4"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
    }

    SECRET_KEY = os.getenv("SECRET_KEY", "bloodvault-secret-key-change-in-production-2026")
    JWT_SECRET = os.getenv("JWT_SECRET", "bloodvault-jwt-secret-change-me")
    JWT_EXPIRY_HOURS = 24