import os


class Config:
    # Секретный ключ – берём из переменной окружения, иначе значение по умолчанию (только для разработки)
    SECRET_KEY = os.environ.get('SECRET_KEY', 'supersecretkey2026')

    # Параметры MySQL (или PostgreSQL) – все берутся из переменных окружения
    DB_USER = os.environ.get('DB_USER', 'dental_user')
    DB_PASSWORD = os.environ.get('DB_PASSWORD', 'strong_password')
    DB_HOST = os.environ.get('DB_HOST', 'localhost')
    DB_PORT = os.environ.get('DB_PORT', '3306')
    DB_NAME = os.environ.get('DB_NAME', 'dental_clinic')

    # Формируем строку подключения к БД (MySQL с драйвером pymysql)
    SQLALCHEMY_DATABASE_URI = f'mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}'

    # Отключаем отслеживание изменений (для производительности)
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Настройки почты (оставляем как есть)
    MAIL_ENABLED = os.environ.get('MAIL_ENABLED', 'False').lower() == 'true'