class Config:
    SECRET_KEY = 'supersecretkey2026'
    DB_USER = 'dental_user'
    DB_PASSWORD = 'strong_password'
    DB_HOST = 'localhost'
    DB_PORT = '3306'
    DB_NAME = 'dental_clinic'
    SQLALCHEMY_DATABASE_URI = f'mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAIL_ENABLED = False