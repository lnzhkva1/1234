from models import db, Doctor, TimeSlot, Appointment, Department
from datetime import date, timedelta
from sqlalchemy import func

# ---------- Вспомогательные функции ----------
def get_planned_working_minutes(doctor_id, start_date, end_date):
    slots = TimeSlot.query.filter(
        TimeSlot.doctor_id == doctor_id,
        TimeSlot.date >= start_date,
        TimeSlot.date <= end_date
    ).all()
    total = 0
    for slot in slots:
        start_h, start_m = map(int, slot.start_time.split(':'))
        end_h, end_m = map(int, slot.end_time.split(':'))
        total += (end_h * 60 + end_m) - (start_h * 60 + start_m)
    return total

def get_actual_worked_minutes(doctor_id, start_date, end_date):
    appointments = Appointment.query.join(TimeSlot).filter(
        TimeSlot.doctor_id == doctor_id,
        TimeSlot.date >= start_date,
        TimeSlot.date <= end_date,
        Appointment.status == 'completed'
    ).all()
    total = 0
    for appt in appointments:
        start_h, start_m = map(int, appt.time_slot.start_time.split(':'))
        end_h, end_m = map(int, appt.time_slot.end_time.split(':'))
        total += (end_h * 60 + end_m) - (start_h * 60 + start_m)
    return total

def calculate_doctor_load(doctor_id, start_date, end_date, threshold_overload=80):
    planned = get_planned_working_minutes(doctor_id, start_date, end_date)
    actual = get_actual_worked_minutes(doctor_id, start_date, end_date)
    if planned == 0:
        return 0.0, False
    load = (actual / planned) * 100
    is_overloaded = load > threshold_overload
    return round(load, 1), is_overloaded

def get_doctor_load_details(doctor_id, start_date, end_date):
    total_slots = TimeSlot.query.filter(
        TimeSlot.doctor_id == doctor_id,
        TimeSlot.date >= start_date,
        TimeSlot.date <= end_date
    ).count()
    booked_slots = TimeSlot.query.filter(
        TimeSlot.doctor_id == doctor_id,
        TimeSlot.date >= start_date,
        TimeSlot.date <= end_date,
        TimeSlot.is_booked == True
    ).count()
    return total_slots, booked_slots

def get_avg_wait_days(doctor_id, start_date, end_date):
    appointments = Appointment.query.join(TimeSlot).filter(
        TimeSlot.doctor_id == doctor_id,
        TimeSlot.date >= start_date,
        TimeSlot.date <= end_date,
        Appointment.status == 'completed'
    ).all()
    if not appointments:
        return None
    total_days = sum((appt.time_slot.date - appt.created_at.date()).days for appt in appointments)
    return round(total_days / len(appointments), 1)

def get_no_show_rate(doctor_id, start_date, end_date):
    total = Appointment.query.join(TimeSlot).filter(
        TimeSlot.doctor_id == doctor_id,
        TimeSlot.date >= start_date,
        TimeSlot.date <= end_date
    ).count()
    if total == 0:
        return 0.0
    no_shows = Appointment.query.join(TimeSlot).filter(
        TimeSlot.doctor_id == doctor_id,
        TimeSlot.date >= start_date,
        TimeSlot.date <= end_date,
        Appointment.status == 'cancelled'
    ).count()
    return round((no_shows / total) * 100, 1)

def get_avg_appointment_duration(doctor_id, start_date, end_date):
    appointments = Appointment.query.join(TimeSlot).filter(
        TimeSlot.doctor_id == doctor_id,
        TimeSlot.date >= start_date,
        TimeSlot.date <= end_date,
        Appointment.status == 'completed'
    ).all()
    if not appointments:
        return None
    total_min = 0
    for appt in appointments:
        start_h, start_m = map(int, appt.time_slot.start_time.split(':'))
        end_h, end_m = map(int, appt.time_slot.end_time.split(':'))
        total_min += (end_h * 60 + end_m) - (start_h * 60 + start_m)
    return round(total_min / len(appointments), 1)

def get_department_doctors(department_id):
    return Doctor.query.filter_by(department_id=department_id).all()

def get_doctor_personal_stats(doctor_id, days=30):
    end = date.today()
    start = end - timedelta(days=days)
    load, _ = calculate_doctor_load(doctor_id, start, end)
    total_patients = Appointment.query.join(TimeSlot).filter(
        TimeSlot.doctor_id == doctor_id,
        TimeSlot.date >= start,
        TimeSlot.date <= end,
        Appointment.status == 'completed'
    ).count()
    avg_duration = get_avg_appointment_duration(doctor_id, start, end)
    no_show = get_no_show_rate(doctor_id, start, end)
    return {
        'load': load,
        'total_patients': total_patients,
        'avg_duration': avg_duration,
        'no_show': no_show
    }

def generate_recommendations(department_id, start_date, end_date):
    doctors = get_department_doctors(department_id)
    recommendations = []
    for doc in doctors:
        load, _ = calculate_doctor_load(doc.id, start_date, end_date)
        if load > 85:
            recommendations.append(f"Врач {doc.name} перегружен ({load}%).")
        elif load < 30:
            recommendations.append(f"Врач {doc.name} недогружен ({load}%).")
        wait = get_avg_wait_days(doc.id, start_date, end_date)
        if wait and wait > 5:
            recommendations.append(f"Ср. время ожидания к {doc.name} — {wait} дней.")
        no_show = get_no_show_rate(doc.id, start_date, end_date)
        if no_show > 10:
            recommendations.append(f"Доля неявок у {doc.name} — {no_show}%.")
    if not recommendations:
        recommendations.append("Показатели в норме.")
    return recommendations

def get_heatmap_data(department_id, start_date, end_date):
    doctors = get_department_doctors(department_id)
    heat = {dow: {h: 0 for h in range(9, 21)} for dow in range(7)}
    for doc in doctors:
        slots = TimeSlot.query.filter(
            TimeSlot.doctor_id == doc.id,
            TimeSlot.date >= start_date,
            TimeSlot.date <= end_date
        ).all()
        for slot in slots:
            dow = slot.date.weekday()
            hour = int(slot.start_time.split(':')[0])
            heat[dow][hour] += 1
    max_val = max(max(hours.values()) for hours in heat.values()) if heat else 1
    for dow in heat:
        for h in heat[dow]:
            heat[dow][h] = heat[dow][h] / max_val if max_val else 0
    return heat

def get_detailed_stats(department_id, start_date, end_date):
    doctors = get_department_doctors(department_id)
    stats = []
    for doc in doctors:
        total_slots, booked_slots = get_doctor_load_details(doc.id, start_date, end_date)
        load, overload = calculate_doctor_load(doc.id, start_date, end_date)
        wait_days = get_avg_wait_days(doc.id, start_date, end_date)
        no_show = get_no_show_rate(doc.id, start_date, end_date)
        avg_duration = get_avg_appointment_duration(doc.id, start_date, end_date)
        stats.append({
            'doctor': doc,
            'load': load,
            'overloaded': overload,
            'wait_days': wait_days,
            'no_show_rate': no_show,
            'avg_duration': avg_duration,
            'total_slots': total_slots,
            'booked_slots': booked_slots
        })
    return stats