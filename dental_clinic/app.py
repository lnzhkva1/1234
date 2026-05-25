from flask import Flask
from flask_login import LoginManager
from flask_bcrypt import Bcrypt
from models import db, User
from config import Config
from auth import auth
from routes import main, admin_bp, head_bp, doctor_bp
from werkzeug.security import generate_password_hash

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'auth.login'

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

app.register_blueprint(auth)
app.register_blueprint(main)
app.register_blueprint(admin_bp)
app.register_blueprint(head_bp)
app.register_blueprint(doctor_bp)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        # Если нет администратора, создаём (но в SQL уже есть)
        if not User.query.filter_by(role='admin').first():
            admin = User(
                email='admin@clinic.ru',
                full_name='Администратор',
                password=generate_password_hash('admin123'),
                role='admin'
            )
            db.session.add(admin)
            db.session.commit()
            print("Создан администратор")
    app.run(debug=True)