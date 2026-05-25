from config import Config

def send_email(to, subject, body):
    if not Config.MAIL_ENABLED:
        print(f"[MOCK] Email to {to}: {subject}\n{body}")
        return True
    return False

def send_appointment_confirmation(patient_email, doctor_name, appointment_date, time_slot, service):
    subj = "Подтверждение записи"
    body = f"Вы записаны к {doctor_name} на {appointment_date} в {time_slot}. Услуга: {service}"
    send_email(patient_email, subj, body)

def send_appointment_reminder(patient_email, doctor_name, appointment_date, time_slot):
    subj = "Напоминание о визите"
    body = f"Напоминаем, что завтра {appointment_date} в {time_slot} приём у {doctor_name}"
    send_email(patient_email, subj, body)