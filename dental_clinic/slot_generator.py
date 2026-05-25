from datetime import datetime, timedelta, date
from models import db, Schedule, TimeSlot

def generate_slots_for_doctor_and_date(doctor_id, target_date):
    weekday = target_date.weekday()
    schedules = Schedule.query.filter_by(doctor_id=doctor_id, day_of_week=weekday).all()
    if not schedules:
        return 0
    created = 0
    for sched in schedules:
        start = datetime.strptime(sched.start_time, '%H:%M')
        end = datetime.strptime(sched.end_time, '%H:%M')
        duration = timedelta(minutes=sched.slot_duration)
        current = start
        break_start = datetime.strptime(sched.break_start, '%H:%M') if sched.break_start else None
        break_end = datetime.strptime(sched.break_end, '%H:%M') if sched.break_end else None
        while current + duration <= end:
            if break_start and break_end and (current >= break_start and current < break_end):
                current = break_end
                continue
            slot_start = current.strftime('%H:%M')
            slot_end = (current + duration).strftime('%H:%M')
            if not TimeSlot.query.filter_by(doctor_id=doctor_id, date=target_date, start_time=slot_start).first():
                ts = TimeSlot(doctor_id=doctor_id, date=target_date, start_time=slot_start, end_time=slot_end)
                db.session.add(ts)
                created += 1
            current += duration
    db.session.commit()
    return created

def generate_slots_for_date_range(doctor_id, start_date, end_date):
    total = 0
    delta = (end_date - start_date).days
    for i in range(delta + 1):
        day = start_date + timedelta(days=i)
        total += generate_slots_for_doctor_and_date(doctor_id, day)
    return total