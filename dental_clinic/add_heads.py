from app import app
from models import db, User
from werkzeug.security import generate_password_hash

with app.app_context():
    heads = [
        ('ivanov@clinic.ru', 'Иванов Иван Иванович', '+79031234568', 'head123'),
        ('petrova@clinic.ru', 'Петрова Екатерина Владимировна', '+79051112233', 'head456'),
        ('sidorov@clinic.ru', 'Сидоров Андрей Николаевич', '+79061114455', 'head789')
    ]
    for email, full_name, phone, password in heads:
        if not User.query.filter_by(email=email).first():
            user = User(email=email, full_name=full_name, phone=phone, password=generate_password_hash(password), role='head')
            db.session.add(user)
    db.session.commit()
    print('Заведующие добавлены')