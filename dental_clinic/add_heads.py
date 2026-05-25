# add_heads.py
from app import app
from models import db, User
from werkzeug.security import generate_password_hash

with app.app_context():
    # Список заведующих: email, ФИО, телефон, пароль
    heads = [
        ('head2@clinic.ru', 'Петрова Екатерина Владимировна', '+79051112233', 'head456'),
        ('head3@clinic.ru', 'Сидоров Андрей Николаевич', '+79061114455', 'head789')
    ]

    for email, full_name, phone, password in heads:
        if User.query.filter_by(email=email).first():
            print(f'Пользователь {email} уже существует, пропускаем')
            continue
        user = User(
            email=email,
            full_name=full_name,
            phone=phone,
            password=generate_password_hash(password),
            role='head'
        )
        db.session.add(user)
    db.session.commit()
    print('Заведующие успешно добавлены (если их не было)')