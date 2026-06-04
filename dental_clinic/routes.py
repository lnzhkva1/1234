from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from functools import wraps
from datetime import datetime, date, timedelta
from models import db, User, Doctor, Schedule, TimeSlot, Appointment, Review, Department, MedicalRecord
from analytics import *
from email_utils import send_appointment_confirmation
from slot_generator import generate_slots_for_date_range
from sqlalchemy import func

main = Blueprint('main', __name__)
admin_bp = Blueprint('admin', __name__, url_prefix='/admin')
head_bp = Blueprint('head', __name__, url_prefix='/head')
doctor_bp = Blueprint('doctor', __name__, url_prefix='/doctor')


def role_required(role):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if not current_user.is_authenticated or current_user.role != role:
                flash('Доступ запрещён', 'danger')
                return redirect(url_for('main.index'))
            return f(*args, **kwargs)

        return decorated

    return decorator


# ---------- Публичные страницы ----------
@main.route('/')
def index():
    doctors = Doctor.query.limit(3).all()
    reviews = Review.query.filter_by(is_approved=True).order_by(Review.created_at.desc()).limit(3).all()
    return render_template('index.html', doctors=doctors, reviews=reviews)


@main.route('/about')
def about():
    return render_template('about.html')


@main.route('/services')
def services():
    services_list = [
        {'name': 'Консультация', 'price': 500, 'description': 'Первичный осмотр', 'icon': 'bi-chat-dots'},
        {'name': 'Гигиена', 'price': 3000, 'description': 'Чистка AirFlow', 'icon': 'bi-droplet'},
        {'name': 'Лечение кариеса', 'price': 3500, 'description': 'Пломба', 'icon': 'bi-eyedropper'},
        {'name': 'Лечение каналов', 'price': 6000, 'description': 'Эндодонтия', 'icon': 'bi-cup-straw'},
        {'name': 'Удаление зуба', 'price': 2000, 'description': 'Экстракция', 'icon': 'bi-scissors'},
        {'name': 'Имплантация', 'price': 35000, 'description': 'Nobel Biocare', 'icon': 'bi-gem'},
        {'name': 'Отбеливание Zoom', 'price': 15000, 'description': 'Кабинетное', 'icon': 'bi-sun'},
        {'name': 'Пломба', 'price': 2500, 'description': 'Световая', 'icon': 'bi-brush'},
    ]
    return render_template('services.html', services=services_list)


@main.route('/doctors_list')
def doctors_list():
    doctors = Doctor.query.all()
    return render_template('doctors_list.html', doctors=doctors)


@main.route('/reviews', methods=['GET', 'POST'])
def reviews():
    if request.method == 'POST':
        if not current_user.is_authenticated:
            flash('Авторизуйтесь, чтобы оставить отзыв', 'warning')
            return redirect(url_for('auth.login'))
        rating = request.form.get('rating', type=int)
        comment = request.form.get('comment')
        if not rating or not comment:
            flash('Заполните все поля', 'danger')
            return redirect(url_for('main.reviews'))
        review = Review(user_id=current_user.id, rating=rating, comment=comment)
        db.session.add(review)
        db.session.commit()
        flash('Спасибо за отзыв!', 'success')
        return redirect(url_for('main.reviews'))
    all_reviews = Review.query.filter_by(is_approved=True).order_by(Review.created_at.desc()).all()
    return render_template('reviews.html', reviews=all_reviews)


@main.route('/contacts')
def contacts():
    return render_template('contacts.html')


@main.route('/faq')
def faq():
    faqs = [
        {'question': 'Нужна ли запись?', 'answer': 'Да.'},
        {'question': 'Как отменить?', 'answer': 'В личном кабинете.'},
        {'question': 'Есть парковка?', 'answer': 'Да.'},
    ]
    return render_template('faq.html', faqs=faqs)


# ---------- Пациент ----------
@main.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'patient':
        upcoming = Appointment.query.join(TimeSlot).filter(
            Appointment.patient_id == current_user.id,
            Appointment.status == 'scheduled',
            TimeSlot.date >= date.today()
        ).order_by(TimeSlot.date, TimeSlot.start_time).all()
        history = Appointment.query.join(TimeSlot).filter(
            Appointment.patient_id == current_user.id,
            Appointment.status != 'scheduled'
        ).order_by(TimeSlot.date.desc()).limit(10).all()
        return render_template('dashboard.html', upcoming=upcoming, history=history, current_date=date.today())
    elif current_user.role == 'doctor':
        return redirect(url_for('doctor.schedule'))
    elif current_user.role == 'head':
        return redirect(url_for('head.dashboard'))
    else:
        return redirect(url_for('admin.departments'))


@main.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        current_user.full_name = request.form.get('full_name')
        current_user.phone = request.form.get('phone')
        db.session.commit()
        flash('Данные обновлены', 'success')
        return redirect(url_for('main.profile'))
    return render_template('profile.html')


@main.route('/schedule')
@login_required
def view_schedule():
    if current_user.role != 'patient':
        flash('Только пациенты могут записываться', 'warning')
        return redirect(url_for('main.index'))
    doctors = Doctor.query.all()
    selected_doctor_id = request.args.get('doctor_id', type=int)
    selected_date_str = request.args.get('date')
    selected_date = datetime.strptime(selected_date_str, '%Y-%m-%d').date() if selected_date_str else date.today()
    slots = []
    if selected_doctor_id:
        slots = TimeSlot.query.filter_by(doctor_id=selected_doctor_id, date=selected_date, is_booked=False).order_by(
            TimeSlot.start_time).all()
    return render_template('schedule.html', doctors=doctors, slots=slots, selected_doctor=selected_doctor_id,
                           selected_date=selected_date)


@main.route('/appointment/<int:slot_id>', methods=['POST'])
@login_required
def book_appointment(slot_id):
    if current_user.role != 'patient':
        flash('Только пациенты могут записываться', 'danger')
        return redirect(url_for('main.index'))
    slot = TimeSlot.query.get_or_404(slot_id)
    if slot.is_booked:
        flash('Слот уже занят', 'danger')
        return redirect(url_for('main.view_schedule'))
    service = request.form.get('service', 'Консультация')
    appointment = Appointment(patient_id=current_user.id, slot_id=slot.id, service=service)
    slot.is_booked = True
    db.session.add(appointment)
    db.session.commit()
    doctor = Doctor.query.get(slot.doctor_id)
    send_appointment_confirmation(current_user.email, doctor.name, slot.date, slot.start_time, service)
    flash('Вы записаны!', 'success')
    return redirect(url_for('main.my_appointments'))


@main.route('/my_appointments')
@login_required
def my_appointments():
    if current_user.role != 'patient':
        flash('Доступ только для пациентов', 'danger')
        return redirect(url_for('main.index'))
    appointments = Appointment.query.join(TimeSlot).filter(
        Appointment.patient_id == current_user.id
    ).order_by(TimeSlot.date.desc()).all()
    return render_template('my_appointments.html', appointments=appointments, current_date=date.today())


@main.route('/cancel_appointment/<int:appointment_id>')
@login_required
def cancel_appointment(appointment_id):
    appt = Appointment.query.get_or_404(appointment_id)
    if appt.patient_id != current_user.id and current_user.role not in ['admin', 'head']:
        flash('Нет прав', 'danger')
        return redirect(url_for('main.my_appointments'))
    slot = TimeSlot.query.get(appt.slot_id)
    slot.is_booked = False
    appt.status = 'cancelled'
    db.session.commit()
    flash('Запись отменена', 'info')
    return redirect(url_for('main.my_appointments'))


@main.route('/reschedule_appointment/<int:appointment_id>', methods=['GET', 'POST'])
@login_required
def reschedule_appointment(appointment_id):
    appt = Appointment.query.get_or_404(appointment_id)
    if appt.patient_id != current_user.id and current_user.role not in ['admin', 'head']:
        flash('Нет прав', 'danger')
        return redirect(url_for('main.my_appointments'))
    if request.method == 'POST':
        new_slot_id = request.form.get('slot_id')
        new_slot = TimeSlot.query.get(new_slot_id)
        if new_slot.is_booked:
            flash('Слот занят', 'danger')
            return redirect(url_for('main.reschedule_appointment', appointment_id=appointment_id))
        old_slot = TimeSlot.query.get(appt.slot_id)
        old_slot.is_booked = False
        appt.slot_id = new_slot.id
        new_slot.is_booked = True
        db.session.commit()
        flash('Запись перенесена', 'success')
        return redirect(url_for('main.my_appointments'))
    free_slots = TimeSlot.query.filter(
        TimeSlot.doctor_id == appt.time_slot.doctor_id,
        TimeSlot.date >= date.today(),
        TimeSlot.is_booked == False
    ).order_by(TimeSlot.date, TimeSlot.start_time).all()
    return render_template('reschedule.html', appointment=appt, slots=free_slots)


# ---------- Администратор ----------
@admin_bp.route('/departments')
@login_required
@role_required('admin')
def departments():
    depts = Department.query.all()
    heads = User.query.filter_by(role='head').all()
    doctors_by_dept = {}
    for dept in depts:
        doctors_by_dept[dept.id] = Doctor.query.filter_by(department_id=dept.id).all()
    return render_template('admin/departments.html',
                           departments=depts,
                           heads=heads,
                           doctors_by_dept=doctors_by_dept)


@admin_bp.route('/add_department', methods=['POST'])
@login_required
@role_required('admin')
def add_department():
    name = request.form.get('name')
    head_id = request.form.get('head_id') or None
    if Department.query.filter_by(name=name).first():
        flash('Отделение уже существует', 'danger')
        return redirect(url_for('admin.departments'))
    dept = Department(name=name, head_id=head_id)
    db.session.add(dept)
    db.session.commit()
    flash('Отделение добавлено', 'success')
    return redirect(url_for('admin.departments'))


@admin_bp.route('/edit_department/<int:id>', methods=['POST'])
@login_required
@role_required('admin')
def edit_department(id):
    dept = Department.query.get_or_404(id)
    dept.head_id = request.form.get('head_id') or None
    db.session.commit()
    flash('Заведующий обновлён', 'success')
    return redirect(url_for('admin.departments'))


@admin_bp.route('/delete_department/<int:id>')
@login_required
@role_required('admin')
def delete_department(id):
    dept = Department.query.get_or_404(id)
    db.session.delete(dept)
    db.session.commit()
    flash('Отделение удалено', 'success')
    return redirect(url_for('admin.departments'))


@admin_bp.route('/add_doctor_to_department/<int:department_id>', methods=['POST'])
@login_required
@role_required('admin')
def add_doctor_to_department(department_id):
    name = request.form.get('name')
    specialty = request.form.get('specialty')
    room = request.form.get('room')
    doctor = Doctor(
        name=name,
        specialty=specialty,
        room=room,
        department_id=department_id
    )
    db.session.add(doctor)
    db.session.commit()
    flash(f'Врач {name} добавлен в отделение', 'success')
    return redirect(url_for('admin.departments'))


@admin_bp.route('/remove_doctor_from_department/<int:doctor_id>')
@login_required
@role_required('admin')
def remove_doctor_from_department(doctor_id):
    doctor = Doctor.query.get_or_404(doctor_id)
    db.session.delete(doctor)
    db.session.commit()
    flash(f'Врач {doctor.name} удалён', 'success')
    return redirect(url_for('admin.departments'))


@admin_bp.route('/doctors')
@login_required
@role_required('admin')
def doctors():
    doctors = Doctor.query.all()
    return render_template('admin/doctors.html', doctors=doctors)


@admin_bp.route('/add_doctor', methods=['POST'])
@login_required
@role_required('admin')
def add_doctor():
    doctor = Doctor(
        name=request.form['name'],
        specialty=request.form['specialty'],
        room=request.form.get('room'),
        department_id=request.form['department_id']
    )
    db.session.add(doctor)
    db.session.commit()
    flash('Врач добавлен', 'success')
    return redirect(url_for('admin.doctors'))


@admin_bp.route('/delete_doctor/<int:id>')
@login_required
@role_required('admin')
def delete_doctor(id):
    doc = Doctor.query.get_or_404(id)
    db.session.delete(doc)
    db.session.commit()
    flash('Врач удалён', 'success')
    return redirect(url_for('admin.doctors'))


@admin_bp.route('/schedules')
@login_required
@role_required('admin')
def schedules():
    doctors = Doctor.query.all()
    schedules = Schedule.query.all()
    return render_template('admin/schedules.html', doctors=doctors, schedules=schedules)


@admin_bp.route('/add_schedule', methods=['POST'])
@login_required
@role_required('admin')
def add_schedule():
    sched = Schedule(
        doctor_id=request.form['doctor_id'],
        day_of_week=request.form['day_of_week'],
        start_time=request.form['start_time'],
        end_time=request.form['end_time'],
        break_start=request.form.get('break_start') or None,
        break_end=request.form.get('break_end') or None,
        slot_duration=int(request.form.get('slot_duration', 30))
    )
    db.session.add(sched)
    db.session.commit()
    flash('Расписание добавлено', 'success')
    return redirect(url_for('admin.schedules'))


@admin_bp.route('/delete_schedule/<int:id>')
@login_required
@role_required('admin')
def delete_schedule(id):
    sched = Schedule.query.get_or_404(id)
    db.session.delete(sched)
    db.session.commit()
    flash('Расписание удалено', 'success')
    return redirect(url_for('admin.schedules'))


@admin_bp.route('/generate_slots/<int:doctor_id>')
@login_required
@role_required('admin')
def generate_slots(doctor_id):
    start = date.today()
    end = start + timedelta(days=30)
    count = generate_slots_for_date_range(doctor_id, start, end)
    flash(f'Сгенерировано {count} слотов', 'success')
    return redirect(url_for('admin.schedules'))


@admin_bp.route('/generate_all_slots')
@login_required
@role_required('admin')
def generate_all_slots():
    doctors = Doctor.query.all()
    total = 0
    for doc in doctors:
        start = date.today()
        end = start + timedelta(days=30)
        count = generate_slots_for_date_range(doc.id, start, end)
        total += count
    flash(f'Сгенерировано {total} слотов для всех врачей', 'success')
    return redirect(url_for('admin.schedules'))


@admin_bp.route('/appointments')
@login_required
@role_required('admin')
def appointments():
    appointments = Appointment.query.join(TimeSlot).order_by(TimeSlot.date.desc(), TimeSlot.start_time).all()
    return render_template('admin/appointments.html', appointments=appointments)


@admin_bp.route('/analytics')
@login_required
@role_required('admin')
def analytics():
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    if start_date:
        start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_date, '%Y-%m-%d').date() if end_date else date.today()
    else:
        start_date = date.today().replace(day=1)
        end_date = date.today()
    departments = Department.query.all()
    data = {}
    for dep in departments:
        data[dep.name] = get_detailed_stats(dep.id, start_date, end_date)
    return render_template('admin/analytics.html', data=data, start_date=start_date, end_date=end_date)


@admin_bp.route('/reviews')
@login_required
@role_required('admin')
def reviews_all():
    reviews = Review.query.order_by(Review.created_at.desc()).all()
    return render_template('admin/reviews_all.html', reviews=reviews)


@admin_bp.route('/approve_review/<int:id>')
@login_required
@role_required('admin')
def approve_review(id):
    rev = Review.query.get_or_404(id)
    rev.is_approved = True
    db.session.commit()
    flash('Отзыв одобрен', 'success')
    return redirect(url_for('admin.reviews_all'))


@admin_bp.route('/delete_review/<int:id>')
@login_required
@role_required('admin')
def delete_review(id):
    rev = Review.query.get_or_404(id)
    db.session.delete(rev)
    db.session.commit()
    flash('Отзыв удалён', 'success')
    return redirect(url_for('admin.reviews_all'))


# ---------- Заведующий отделением ----------
@head_bp.route('/dashboard')
@login_required
@role_required('head')
def dashboard():
    department = Department.query.filter_by(head_id=current_user.id).first()
    if not department:
        flash('Вы не привязаны к отделению', 'danger')
        return redirect(url_for('main.index'))
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    if start_date:
        start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_date, '%Y-%m-%d').date() if end_date else date.today()
    else:
        start_date = date.today().replace(day=1)
        end_date = date.today()

    stats = get_detailed_stats(department.id, start_date, end_date)
    recommendations = generate_recommendations(department.id, start_date, end_date)
    heatmap = get_heatmap_data(department.id, start_date, end_date)

    # Данные для динамики записей по дням (daily_stats)
    doctor_ids = [d.id for d in Doctor.query.filter_by(department_id=department.id).all()]
    daily_query = db.session.query(
        TimeSlot.date,
        func.count(Appointment.id).label('count')
    ).join(Appointment, Appointment.slot_id == TimeSlot.id) \
        .filter(TimeSlot.doctor_id.in_(doctor_ids),
                TimeSlot.date >= start_date,
                TimeSlot.date <= end_date) \
        .group_by(TimeSlot.date) \
        .order_by(TimeSlot.date).all()

    daily_labels = [str(row.date) for row in daily_query]
    daily_values = [row.count for row in daily_query]
    daily_stats = {'labels': daily_labels, 'values': daily_values}

    return render_template('head/dashboard.html',
                           department=department,
                           stats=stats,
                           recommendations=recommendations,
                           heatmap=heatmap,
                           start_date=start_date,
                           end_date=end_date,
                           daily_stats=daily_stats)


@head_bp.route('/doctors')
@login_required
@role_required('head')
def doctors():
    department = Department.query.filter_by(head_id=current_user.id).first()
    if not department:
        flash('Отделение не найдено', 'danger')
        return redirect(url_for('main.index'))
    doctors = Doctor.query.filter_by(department_id=department.id).all()
    return render_template('head/doctors.html', doctors=doctors, department=department)


@head_bp.route('/appointments')
@login_required
@role_required('head')
def appointments():
    department = Department.query.filter_by(head_id=current_user.id).first()
    if not department:
        flash('Отделение не найдено', 'danger')
        return redirect(url_for('main.index'))
    doc_ids = [doc.id for doc in Doctor.query.filter_by(department_id=department.id).all()]
    appointments = Appointment.query.join(TimeSlot).filter(TimeSlot.doctor_id.in_(doc_ids)).order_by(
        TimeSlot.date.desc()).all()
    return render_template('head/appointments.html', appointments=appointments)


@head_bp.route('/reviews')
@login_required
@role_required('head')
def reviews():
    department = Department.query.filter_by(head_id=current_user.id).first()
    if not department:
        flash('Отделение не найдено', 'danger')
        return redirect(url_for('main.index'))
    reviews = Review.query.filter_by(is_approved=True).order_by(Review.created_at.desc()).all()
    return render_template('head/reviews.html', reviews=reviews)


# ---------- Врач ----------
@doctor_bp.route('/schedule')
@login_required
@role_required('doctor')
def schedule():
    doctor = Doctor.query.filter_by(user_id=current_user.id).first()
    if not doctor:
        flash('Профиль врача не привязан', 'danger')
        return redirect(url_for('main.dashboard'))
    slots = TimeSlot.query.filter_by(doctor_id=doctor.id).filter(TimeSlot.date >= date.today()).order_by(TimeSlot.date,
                                                                                                         TimeSlot.start_time).all()
    return render_template('doctor/schedule.html', slots=slots, doctor=doctor)


@doctor_bp.route('/complete_appointment/<int:appointment_id>', methods=['POST'])
@login_required
@role_required('doctor')
def complete_appointment(appointment_id):
    appt = Appointment.query.get_or_404(appointment_id)
    doctor = Doctor.query.filter_by(user_id=current_user.id).first()
    if appt.time_slot.doctor_id != doctor.id:
        flash('Нет прав', 'danger')
        return redirect(url_for('doctor.schedule'))
    action = request.form.get('action')
    wait_time = request.form.get('actual_wait_time', type=int)
    if action == 'no_show':
        appt.status = 'cancelled'
        appt.time_slot.is_booked = False
        flash('Пациент не явился', 'warning')
    else:
        if wait_time:
            appt.actual_wait_time = wait_time
        appt.status = 'completed'
        flash('Приём завершён', 'success')
    db.session.commit()
    return redirect(url_for('doctor.schedule'))


@doctor_bp.route('/stats')
@login_required
@role_required('doctor')
def stats():
    doctor = Doctor.query.filter_by(user_id=current_user.id).first()
    if not doctor:
        flash('Профиль врача не привязан', 'danger')
        return redirect(url_for('main.dashboard'))
    stats = get_doctor_personal_stats(doctor.id)
    return render_template('doctor/stats.html', doctor=doctor, stats=stats)


@doctor_bp.route('/set_break', methods=['GET', 'POST'])
@login_required
@role_required('doctor')
def set_break():
    doctor = Doctor.query.filter_by(user_id=current_user.id).first()
    if not doctor:
        flash('Профиль врача не найден', 'danger')
        return redirect(url_for('doctor.schedule'))
    if request.method == 'POST':
        break_date = datetime.strptime(request.form['date'], '%Y-%m-%d').date()
        start_time = request.form['start_time']
        end_time = request.form['end_time']
        overlapping = TimeSlot.query.filter(
            TimeSlot.doctor_id == doctor.id,
            TimeSlot.date == break_date,
            TimeSlot.start_time < end_time,
            TimeSlot.end_time > start_time
        ).all()
        for slot in overlapping:
            if slot.appointment and slot.appointment.status == 'scheduled':
                flash(f'Слот {slot.start_time}-{slot.end_time} уже занят пациентом', 'danger')
                return redirect(url_for('doctor.set_break'))
            db.session.delete(slot)
        break_slot = TimeSlot(
            doctor_id=doctor.id,
            date=break_date,
            start_time=start_time,
            end_time=end_time,
            is_booked=True
        )
        db.session.add(break_slot)
        db.session.commit()
        flash(f'Перерыв {start_time}-{end_time} на {break_date} установлен', 'success')
        return redirect(url_for('doctor.schedule'))
    return render_template('doctor/set_break.html', doctor=doctor, current_date=date.today())


@doctor_bp.route('/patient_record/<int:patient_id>')
@login_required
@role_required('doctor')
def patient_record(patient_id):
    doctor = Doctor.query.filter_by(user_id=current_user.id).first()
    if not doctor:
        flash('Профиль врача не найден', 'danger')
        return redirect(url_for('main.dashboard'))
    patient = User.query.get_or_404(patient_id)
    has_appointments = Appointment.query.join(TimeSlot).filter(
        TimeSlot.doctor_id == doctor.id,
        Appointment.patient_id == patient_id
    ).first()
    if not has_appointments and current_user.role != 'admin':
        flash('У вас нет доступа к карте этого пациента', 'danger')
        return redirect(url_for('doctor.schedule'))
    records = MedicalRecord.query.filter_by(patient_id=patient_id, doctor_id=doctor.id).order_by(
        MedicalRecord.record_date.desc()).all()
    appointments = Appointment.query.join(TimeSlot).filter(
        TimeSlot.doctor_id == doctor.id,
        Appointment.patient_id == patient_id
    ).order_by(TimeSlot.date.desc()).all()
    return render_template('doctor/patient_record.html', patient=patient, records=records, appointments=appointments)


@doctor_bp.route('/add_record/<int:patient_id>', methods=['POST'])
@login_required
@role_required('doctor')
def add_record(patient_id):
    doctor = Doctor.query.filter_by(user_id=current_user.id).first()
    if not doctor:
        flash('Профиль врача не найден', 'danger')
        return redirect(url_for('main.dashboard'))
    diagnosis = request.form.get('diagnosis')
    treatment_plan = request.form.get('treatment_plan')
    prescription = request.form.get('prescription')
    notes = request.form.get('notes')
    follow_up = request.form.get('follow_up_date')
    follow_up_date = datetime.strptime(follow_up, '%Y-%m-%d').date() if follow_up else None
    record = MedicalRecord(
        patient_id=patient_id,
        doctor_id=doctor.id,
        diagnosis=diagnosis,
        treatment_plan=treatment_plan,
        prescription=prescription,
        notes=notes,
        follow_up_date=follow_up_date
    )
    db.session.add(record)
    db.session.commit()
    flash('Запись добавлена в медицинскую карту', 'success')
    return redirect(url_for('doctor.patient_record', patient_id=patient_id))


@doctor_bp.route('/today_patients')
@login_required
@role_required('doctor')
def today_patients():
    doctor = Doctor.query.filter_by(user_id=current_user.id).first()
    if not doctor:
        flash('Профиль врача не найден', 'danger')
        return redirect(url_for('main.dashboard'))
    today = date.today()
    tomorrow = today + timedelta(days=1)
    slots_today = TimeSlot.query.filter(
        TimeSlot.doctor_id == doctor.id,
        TimeSlot.date == today,
        TimeSlot.is_booked == True
    ).all()
    slots_tomorrow = TimeSlot.query.filter(
        TimeSlot.doctor_id == doctor.id,
        TimeSlot.date == tomorrow,
        TimeSlot.is_booked == True
    ).all()
    appointments_today = [slot.appointment for slot in slots_today if
                          slot.appointment and slot.appointment.status == 'scheduled']
    appointments_tomorrow = [slot.appointment for slot in slots_tomorrow if
                             slot.appointment and slot.appointment.status == 'scheduled']
    return render_template('doctor/today_patients.html',
                           today=appointments_today,
                           tomorrow=appointments_tomorrow,
                           today_date=today,
                           tomorrow_date=tomorrow)


@doctor_bp.route('/stats_detailed')
@login_required
@role_required('doctor')
def stats_detailed():
    doctor = Doctor.query.filter_by(user_id=current_user.id).first()
    if not doctor:
        flash('Профиль врача не найден', 'danger')
        return redirect(url_for('main.dashboard'))

    months = []
    completed_counts = []
    cancelled_counts = []
    for i in range(5, -1, -1):
        month_start = date.today().replace(day=1) - timedelta(days=30 * i)
        month_end = (month_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        months.append(month_start.strftime('%b %Y'))
        comp = Appointment.query.join(TimeSlot).filter(
            TimeSlot.doctor_id == doctor.id,
            TimeSlot.date >= month_start,
            TimeSlot.date <= month_end,
            Appointment.status == 'completed'
        ).count()
        canc = Appointment.query.join(TimeSlot).filter(
            TimeSlot.doctor_id == doctor.id,
            TimeSlot.date >= month_start,
            TimeSlot.date <= month_end,
            Appointment.status == 'cancelled'
        ).count()
        completed_counts.append(comp)
        cancelled_counts.append(canc)

    weekday_names = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']
    weekday_load = []
    for w in range(7):
        dow_mysql = (w + 2 if w < 6 else 1)
        slots_count = TimeSlot.query.filter(
            TimeSlot.doctor_id == doctor.id,
            TimeSlot.date >= date.today() - timedelta(days=90),
            func.dayofweek(TimeSlot.date) == dow_mysql
        ).count()
        booked_count = TimeSlot.query.filter(
            TimeSlot.doctor_id == doctor.id,
            TimeSlot.date >= date.today() - timedelta(days=90),
            func.dayofweek(TimeSlot.date) == dow_mysql,
            TimeSlot.is_booked == True
        ).count()
        load = round(booked_count / slots_count * 100, 1) if slots_count else 0
        weekday_load.append(load)

    return render_template('doctor/stats_detailed.html',
                           doctor=doctor,
                           months=months,
                           completed=completed_counts,
                           cancelled=cancelled_counts,
                           weekday_names=weekday_names,
                           weekday_load=weekday_load)