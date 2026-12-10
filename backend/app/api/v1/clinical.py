"""
Clinical API Endpoints

This module defines FastAPI endpoints for the clinical/business system:
- Patient profile management
- Consultation lifecycle
- Appointment scheduling
- Consultation notes
"""

from fastapi import APIRouter, Depends, HTTPException, status, Body
from sqlalchemy import func
from sqlalchemy.orm import Session
from typing import List
from uuid import UUID
import asyncio
import logging
from datetime import datetime, date as date_type

from app.db.session import get_db
from app.core.auth import get_current_user
from app.core.rbac import require_patient, require_doctor, require_admin
from app.core.authorization import check_doctor_patient_access
from app.models.user import User
from app.models.patient import Patient
from app.models.doctor import Doctor
from app.models.consultation import Consultation
from app.models.appointment import Appointment
from app.models.consultation_note import ConsultationNote
from app.models.prescription import Prescription
from app.models.prescription_document import PrescriptionDocument
from app.services.sqs_service import sqs_service
from app.services.pdf_service import pdf_service
from app.services.s3_service import s3_service
from app.services.ses_service import ses_service
from app.schemas.clinical import (
    PatientCreate, PatientUpdate, PatientResponse, PatientWithConsultations,
    DoctorCreate, DoctorUpdate, DoctorResponse, DoctorWithConsultations,
    ConsultationCreate, ConsultationUpdate, ConsultationResponse, ConsultationWithDetails,
    AppointmentCreate, AppointmentUpdate, AppointmentResponse,
    ConsultationNoteCreate, ConsultationNoteUpdate, ConsultationNoteResponse,
    PrescriptionCreate, PrescriptionUpdate, PrescriptionResponse, PrescriptionDocumentResponse,
    SESSION_CAPACITY, DAILY_CAPACITY
)

router = APIRouter()
logger = logging.getLogger(__name__)


# ============ Patient Endpoints ============

@router.get("/patients", response_model=List[PatientResponse], dependencies=[Depends(require_doctor)])
async def list_patients(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    List all patients in the database.

    This endpoint is for the doctor client search / patient directory.
    Any authenticated doctor can view the full patient directory.
    """
    patients = db.query(Patient).all()

    return [PatientResponse.model_validate(p) for p in patients]


@router.post("/patients", response_model=PatientResponse, status_code=status.HTTP_201_CREATED)
async def create_patient(
    patient_data: PatientCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient)
):
    """
    Create a new patient profile.
    
    Only patients can create their own profile.
    """
    # Check if patient already exists for this user
    existing_patient = db.query(Patient).filter(Patient.user_id == patient_data.user_id).first()
    if existing_patient:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Patient profile already exists for this user"
        )
    
    # Generate client_id (AYU-XXXXXX format)
    # For now, use a simple increment. In production, use a sequence or counter
    last_patient = db.query(Patient).order_by(Patient.id.desc()).first()
    if last_patient and last_patient.client_id:
        last_number = int(last_patient.client_id.split("-")[1])
        new_number = last_number + 1
    else:
        new_number = 1
    
    client_id = f"AYU-{new_number:06d}"
    
    patient = Patient(
        client_id=client_id,
        user_id=patient_data.user_id,
        cognito_sub=patient_data.cognito_sub,
        full_name=patient_data.full_name,
        date_of_birth=patient_data.date_of_birth,
        age=patient_data.age,
        gender=patient_data.gender,
        phone=patient_data.phone,
        email=patient_data.email,
        city=patient_data.city,
        state=patient_data.state
    )
    
    db.add(patient)
    db.commit()
    db.refresh(patient)
    
    return patient


@router.get("/patients/me", response_model=PatientResponse)
async def get_my_patient_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient)
):
    """
    Get the current patient's profile.
    """
    patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient profile not found"
        )
    
    return patient


@router.put("/patients/me", response_model=PatientResponse)
async def update_my_patient_profile(
    patient_data: PatientUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient)
):
    """
    Update the current patient's profile.
    """
    patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient profile not found"
        )
    
    # Update fields if provided
    for field, value in patient_data.model_dump(exclude_unset=True).items():
        setattr(patient, field, value)
    
    db.commit()
    db.refresh(patient)
    
    return patient


@router.get("/patients/{patient_id}", response_model=PatientResponse, dependencies=[Depends(require_doctor)])
async def get_patient(
    patient_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get a specific patient by ID (doctor only).
    
    Doctors can only access patients they have consultations with.
    """
    # Check doctor-patient authorization
    check_doctor_patient_access(current_user, patient_id, db)
    
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    
    return PatientResponse.model_validate(patient)


@router.get("/patients/me/consultations", response_model=List[ConsultationWithDetails])
async def get_my_consultations(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient)
):
    """
    Get current patient's consultations.
    """
    patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient profile not found"
        )
    
    consultations = db.query(Consultation).filter(
        Consultation.patient_id == patient.id
    ).order_by(Consultation.created_at.desc()).all()

    # Batch-fetch appointments for all consultations (avoids N+1 queries)
    appointment_map = {}
    if consultations:
        consultation_ids = [c.id for c in consultations]
        for appt in db.query(Appointment).filter(
            Appointment.consultation_id.in_(consultation_ids)
        ).all():
            appointment_map[appt.consultation_id] = appt

    # Add patient and appointment details to each consultation
    result = []
    for consultation in consultations:
        appointment = appointment_map.get(consultation.id)
        result.append(ConsultationWithDetails(
            **consultation.to_dict(),
            patient=patient.to_dict(),
            doctor=None,
            appointment=appointment.to_dict() if appointment else None,
            notes=None
        ))

    return result


@router.get("/patients/{patient_id}/consultations", response_model=PatientWithConsultations)
async def get_patient_consultations(
    patient_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Get a patient's consultation history.

    Any doctor can view a patient profile, but only sees consultations
    assigned to themselves - other doctors' records stay private.
    """
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found"
        )

    doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found"
        )

    consultations = db.query(Consultation).filter(
        Consultation.patient_id == patient_id,
        Consultation.doctor_id == doctor.id
    ).order_by(Consultation.created_at.desc()).all()

    # Batch-fetch appointments for all consultations (avoids N+1 queries)
    appointment_map = {}
    if consultations:
        consultation_ids = [c.id for c in consultations]
        for appt in db.query(Appointment).filter(
            Appointment.consultation_id.in_(consultation_ids)
        ).all():
            appointment_map[appt.consultation_id] = appt

    consultation_details = []
    for consultation in consultations:
        appointment = appointment_map.get(consultation.id)
        consultation_details.append(ConsultationWithDetails(
            **consultation.to_dict(),
            patient=None,
            doctor=None,
            appointment=appointment.to_dict() if appointment else None,
            notes=None
        ))

    return PatientWithConsultations(
        **patient.to_dict(),
        consultations=consultation_details
    )


# ============ Doctor Endpoints ============

@router.post("/doctors", response_model=DoctorResponse, status_code=status.HTTP_201_CREATED)
async def create_doctor(
    doctor_data: DoctorCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    """
    Create a new doctor profile.
    
    Only admins can create doctor profiles.
    """
    # Check if doctor already exists for this user
    existing_doctor = db.query(Doctor).filter(Doctor.user_id == doctor_data.user_id).first()
    if existing_doctor:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Doctor profile already exists for this user"
        )
    
    doctor = Doctor(
        user_id=doctor_data.user_id,
        cognito_sub=doctor_data.cognito_sub,
        name=doctor_data.name,
        qualifications=doctor_data.qualifications,
        specialization=doctor_data.specialization,
        status="active"
    )
    
    db.add(doctor)
    db.commit()
    db.refresh(doctor)
    
    return doctor


@router.get("/doctors/me", response_model=DoctorResponse)
async def get_my_doctor_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Get the current doctor's profile.
    """
    doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found"
        )
    
    return doctor


@router.put("/doctors/me", response_model=DoctorResponse)
async def update_my_doctor_profile(
    doctor_data: DoctorUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Update the current doctor's profile.
    """
    doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found"
        )
    
    # Update fields if provided
    for field, value in doctor_data.model_dump(exclude_unset=True).items():
        setattr(doctor, field, value)
    
    db.commit()
    db.refresh(doctor)
    
    return doctor


@router.get("/doctors", response_model=List[DoctorResponse])
async def list_doctors(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    """
    List all doctors.
    
    Only admins can list all doctors.
    """
    doctors = db.query(Doctor).filter(Doctor.status == "active").all()
    return doctors


# ============ Consultation Endpoints ============

@router.post("/consultations", response_model=ConsultationResponse, status_code=status.HTTP_201_CREATED)
async def create_consultation(
    consultation_data: ConsultationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_patient)
):
    """
    Create a new consultation request.
    
    Only patients can create consultations.
    """
    # Verify patient ownership
    patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient profile not found"
        )
    
    # Get the first active doctor (in production, this should be configurable)
    doctor = db.query(Doctor).filter(Doctor.status == "active").first()
    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active doctors available"
        )

    # In-clinic slot booking: date + session must be provided together
    has_slot = consultation_data.scheduled_date is not None or consultation_data.session is not None
    if has_slot and (consultation_data.scheduled_date is None or consultation_data.session is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Both scheduled_date and session are required for slot booking"
        )

    appointment_status = "APPOINTMENT_BOOKED"
    appointment_kwargs = {}
    if has_slot:
        if consultation_data.scheduled_date < date_type.today():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot book a consultation for a past date"
            )

        # Capacity checks: max SESSION_CAPACITY per session, DAILY_CAPACITY per day
        active_statuses = (
            "WAITING_FOR_CONSULTATION",
            "APPOINTMENT_BOOKED",
            "WAITING_FOR_MEETING_SCHEDULE",
            "MEETING_SCHEDULED",
        )
        # Appointments for the day joined with their patient_id (single query)
        day_rows = (
            db.query(Appointment, Consultation.patient_id)
            .join(Consultation, Appointment.consultation_id == Consultation.id)
            .filter(
                Consultation.doctor_id == doctor.id,
                Appointment.scheduled_date == consultation_data.scheduled_date,
                Appointment.status.in_(active_statuses),
            )
            .all()
        )
        if len(day_rows) >= DAILY_CAPACITY:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"This date is fully booked ({DAILY_CAPACITY} patients per day)"
            )
        session_rows = [row for row in day_rows if row[0].session == consultation_data.session]
        if len(session_rows) >= SESSION_CAPACITY:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"The {consultation_data.session.lower()} session is fully booked ({SESSION_CAPACITY} patients per session)"
            )

        # Prevent the same patient double-booking the same slot
        if any(row[1] == patient.id for row in session_rows):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You already have a consultation booked for this session"
            )

        appointment_status = "WAITING_FOR_CONSULTATION"
        appointment_kwargs = {
            "scheduled_date": consultation_data.scheduled_date,
            "session": consultation_data.session,
        }

    consultation_status = appointment_status if has_slot else "APPOINTMENT_BOOKED"
    consultation = Consultation(
        patient_id=patient.id,
        doctor_id=doctor.id,
        reason=consultation_data.reason,
        description=consultation_data.description,
        consultation_status=consultation_status
    )

    db.add(consultation)
    db.commit()
    db.refresh(consultation)

    # Create appointment record
    appointment = Appointment(
        consultation_id=consultation.id,
        status=appointment_status,
        **appointment_kwargs
    )
    db.add(appointment)
    db.commit()
    
    # Queue email notification for consultation booking
    try:
        from app.models.user import User as UserModel
        patient_user = db.query(UserModel).filter(UserModel.id == patient.user_id).first()
        if patient_user:
            await asyncio.to_thread(
                sqs_service.send_email_message,
                user_id=str(patient_user.id),
                event_type='CONSULTATION_BOOKED',
                recipient_email=patient_user.email,
                subject='Consultation Booking Confirmed – Agamitra.ai',
                body=f'Your consultation booking with Agamitra.ai has been confirmed.',
                metadata={
                    'patient_name': patient.full_name,
                    'day': consultation_data.scheduled_date.isoformat() if consultation_data.scheduled_date else 'To be scheduled',
                    'session': consultation_data.session or 'To be scheduled',
                    'doctor_name': doctor.name
                }
            )
    except Exception as e:
        # Log error but don't fail the request
        print(f"Failed to queue consultation booking email: {str(e)}")
    
    return consultation


@router.get("/consultations/{consultation_id}", response_model=ConsultationWithDetails)
async def get_consultation(
    consultation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get a consultation by ID.
    
    Patients can only access their own consultations.
    Doctors can access consultations they are assigned to.
    """
    consultation = db.query(Consultation).filter(Consultation.id == consultation_id).first()
    if not consultation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation not found"
        )
    
    # Check authorization
    if current_user.role == "patient":
        patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
        if not patient or consultation.patient_id != patient.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this consultation"
            )
    elif current_user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
        if not doctor or consultation.doctor_id != doctor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this consultation"
            )
    
    # Get related data
    patient = db.query(Patient).filter(Patient.id == consultation.patient_id).first()
    doctor = db.query(Doctor).filter(Doctor.id == consultation.doctor_id).first()
    appointment = db.query(Appointment).filter(Appointment.consultation_id == consultation.id).first()
    notes = db.query(ConsultationNote).filter(ConsultationNote.consultation_id == consultation.id).first()
    
    return ConsultationWithDetails(
        **consultation.to_dict(),
        patient=patient.to_dict() if patient else None,
        doctor=doctor.to_dict() if doctor else None,
        appointment=appointment.to_dict() if appointment else None,
        notes=notes.to_dict() if notes else None
    )


@router.put("/consultations/{consultation_id}/status", response_model=ConsultationResponse)
async def update_consultation_status(
    consultation_id: UUID,
    consultation_data: ConsultationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Update consultation status.
    
    Only doctors can update consultation status.
    """
    consultation = db.query(Consultation).filter(Consultation.id == consultation_id).first()
    if not consultation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation not found"
        )
    
    # Verify doctor is assigned to this consultation
    doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
    if not doctor or consultation.doctor_id != doctor.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update this consultation"
        )
    
    # Enforce start/end-once semantics for in-clinic consultations
    update_data = consultation_data.model_dump(exclude_unset=True)
    if 'started_at' in update_data:
        if consultation.started_at is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Consultation has already been started"
            )
        if consultation.consultation_status in ("CONSULTATION_COMPLETED", "CONSULTATION_CLOSED"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot start a completed consultation"
            )
    if update_data.get('consultation_status') == 'CONSULTATION_COMPLETED':
        if consultation.consultation_status in ("CONSULTATION_COMPLETED", "CONSULTATION_CLOSED"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Consultation is already completed"
            )
        if consultation.started_at is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Consultation must be started before it can be completed"
            )

    # Update fields if provided
    for field, value in update_data.items():
        setattr(consultation, field, value)

    # Keep the linked appointment's status in sync - appointments.status
    # follows the same state machine and must not be left stale
    # (e.g. marking a consultation complete must also move the appointment
    # out of MEETING_SCHEDULED).
    if 'consultation_status' in update_data:
        appointment = db.query(Appointment).filter(
            Appointment.consultation_id == consultation.id
        ).first()
        if appointment:
            appointment.status = update_data['consultation_status']

    db.commit()
    db.refresh(consultation)

    return consultation


@router.get("/doctors/me/consultations", response_model=List[ConsultationWithDetails])
async def get_doctor_consultations(
    status_filter: str = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Get doctor's consultations with optional status filter.
    """
    doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found"
        )
    
    query = db.query(Consultation).filter(Consultation.doctor_id == doctor.id)
    
    if status_filter:
        query = query.filter(Consultation.consultation_status == status_filter)
    
    consultations = query.order_by(Consultation.created_at.desc()).all()

    # Batch-fetch patients and appointments (avoids N+1 queries)
    patient_map = {}
    appointment_map = {}
    if consultations:
        patient_ids = list({c.patient_id for c in consultations})
        consultation_ids = [c.id for c in consultations]
        for p in db.query(Patient).filter(Patient.id.in_(patient_ids)).all():
            patient_map[p.id] = p
        for appt in db.query(Appointment).filter(
            Appointment.consultation_id.in_(consultation_ids)
        ).all():
            appointment_map[appt.consultation_id] = appt

    # Add patient and appointment details to each consultation
    result = []
    for consultation in consultations:
        patient = patient_map.get(consultation.patient_id)
        appointment = appointment_map.get(consultation.id)
        result.append(ConsultationWithDetails(
            **consultation.to_dict(),
            patient=patient.to_dict() if patient else None,
            doctor=None,
            appointment=appointment.to_dict() if appointment else None,
            notes=None
        ))

    return result


@router.get("/doctors/me/appointments/calendar")
async def get_appointment_calendar(
    month: str = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Get appointment counts per day for the current month (YYYY-MM).
    Returns a map of 'YYYY-MM-DD' -> number of active appointments.
    """
    doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found"
        )

    # Default to current month
    if month:
        try:
            year, mon = int(month.split("-")[0]), int(month.split("-")[1])
        except (ValueError, IndexError):
            raise HTTPException(status_code=400, detail="month must be in YYYY-MM format")
    else:
        now = datetime.now()
        year, mon = now.year, now.month

    from calendar import monthrange
    last_day = monthrange(year, mon)[1]
    month_start = date_type(year, mon, 1)
    month_end = date_type(year, mon, last_day)

    active_statuses = (
        "WAITING_FOR_CONSULTATION",
        "APPOINTMENT_BOOKED",
        "WAITING_FOR_MEETING_SCHEDULE",
        "MEETING_SCHEDULED",
    )

    rows = (
        db.query(Appointment.scheduled_date, func.count(Appointment.id))
        .join(Consultation, Appointment.consultation_id == Consultation.id)
        .filter(
            Consultation.doctor_id == doctor.id,
            Appointment.scheduled_date >= month_start,
            Appointment.scheduled_date <= month_end,
            Appointment.status.in_(active_statuses),
        )
        .group_by(Appointment.scheduled_date)
        .all()
    )

    counts = {d.isoformat(): 0 for d in
              (month_start.fromordinal(month_start.toordinal() + i) for i in range(last_day))}
    for scheduled_date, count in rows:
        if scheduled_date:
            counts[scheduled_date.isoformat()] = count

    return {"month": f"{year:04d}-{mon:02d}", "counts": counts}


@router.get("/doctors/me/appointments/day")
async def get_appointments_for_day(
    date: str = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Get appointments for a specific date (YYYY-MM-DD) for the current doctor.
    Returns appointments ordered by booking time (consultation.created_at ASC),
    each with patient and consultation details for the day-view popup.
    """
    doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found"
        )

    if not date:
        raise HTTPException(status_code=400, detail="date parameter is required (YYYY-MM-DD)")
    try:
        target_date = date_type.fromisoformat(date)
    except ValueError:
        raise HTTPException(status_code=400, detail="date must be in YYYY-MM-DD format")

    active_statuses = (
        "WAITING_FOR_CONSULTATION",
        "APPOINTMENT_BOOKED",
        "WAITING_FOR_MEETING_SCHEDULE",
        "MEETING_SCHEDULED",
        "CONSULTATION_COMPLETED",
        "WAITING_FOR_DOCTOR_REPORT",
        "REPORT_UPLOADED",
        "REPORT_SENT",
        "CONSULTATION_CLOSED",
    )

    rows = (
        db.query(Appointment, Consultation, Patient)
        .join(Consultation, Appointment.consultation_id == Consultation.id)
        .join(Patient, Consultation.patient_id == Patient.id)
        .filter(
            Consultation.doctor_id == doctor.id,
            Appointment.scheduled_date == target_date,
            Appointment.status.in_(active_statuses),
        )
        .order_by(Consultation.created_at.asc())
        .all()
    )

    return [
        {
            "appointment_id": str(appointment.id),
            "session": appointment.session,
            "status": appointment.status,
            "scheduled_date": appointment.scheduled_date.isoformat() if appointment.scheduled_date else None,
            "patient_id": str(patient.id),
            "patient_name": patient.full_name,
            "client_id": patient.client_id,
            "consultation_id": str(consultation.id),
            "reason": consultation.reason,
            "consultation_status": consultation.consultation_status,
            "started_at": consultation.started_at.isoformat() if consultation.started_at else None,
            "completed_at": consultation.completed_at.isoformat() if consultation.completed_at else None,
            "booked_at": consultation.created_at.isoformat() if consultation.created_at else None,
        }
        for appointment, consultation, patient in rows
    ]


@router.put("/consultations/{consultation_id}/intake", response_model=ConsultationResponse)
async def save_consultation_intake(
    consultation_id: UUID,
    intake_data: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Save structured Ayurvedic intake data for a consultation.

    Stores the payload in consultations.intake_data (JSONB) and, if a
    'prakriti' value is included, persists it on the patient record as the
    permanent birth-constitution baseline.

    Only doctors assigned to the consultation can save intake data.
    """
    consultation = db.query(Consultation).filter(Consultation.id == consultation_id).first()
    if not consultation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation not found"
        )

    doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
    if not doctor or consultation.doctor_id != doctor.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update this consultation"
        )

    consultation.intake_data = intake_data

    # Prakriti is a patient-level permanent baseline - persist corrections too
    prakriti = intake_data.get('prakriti') if isinstance(intake_data, dict) else None
    if prakriti:
        patient = db.query(Patient).filter(Patient.id == consultation.patient_id).first()
        if patient:
            patient.prakriti = prakriti

    db.commit()
    db.refresh(consultation)

    # Regenerate the intake report PDF (latest version only). Failures here
    # must not fail the intake save itself.
    try:
        _regenerate_intake_report(db, consultation, doctor, current_user, intake_data)
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to regenerate intake report for consultation {consultation_id}: {str(e)}", exc_info=True)

    return consultation


def _regenerate_intake_report(db: Session, consultation: Consultation, doctor: Doctor, current_user: User, intake_data: dict):
    """
    (Re)generate the intake report PDF for a consultation.

    Deletes any previous intake_report rows/S3 objects so only the latest
    version exists, then creates a new Report row with upload_status=COMPLETED
    and processing_status=SKIPPED (intake PDFs are not sent to RAG).
    """
    from app.models.report import Report

    # Remove previous intake report versions
    old_reports = db.query(Report).filter(
        Report.consultation_id == consultation.id,
        Report.report_type == 'intake_report'
    ).all()
    for old in old_reports:
        try:
            s3_service.delete_object(old.s3_object_key)
        except Exception as e:
            logger.warning(f"Failed to delete old intake report {old.s3_object_key}: {str(e)}")
        db.delete(old)

    patient = db.query(Patient).filter(Patient.id == consultation.patient_id).first()
    appointment = db.query(Appointment).filter(Appointment.consultation_id == consultation.id).first()
    prescriptions = db.query(Prescription).filter(
        Prescription.consultation_id == consultation.id
    ).order_by(Prescription.created_at.asc()).all()

    consultation_date = (
        appointment.scheduled_date.strftime('%Y-%m-%d')
        if appointment and appointment.scheduled_date
        else consultation.created_at.strftime('%Y-%m-%d')
    )

    pdf_buffer = pdf_service.generate_intake_report_pdf(
        patient_name=patient.full_name if patient else 'N/A',
        patient_email=patient.email if patient else '',
        doctor_name=doctor.name,
        doctor_qualifications=doctor.qualifications or 'N/A',
        consultation_id=str(consultation.id),
        consultation_date=consultation_date,
        intake_data=intake_data or {},
        prescriptions=[
            {
                'name': p.name,
                'aushadha_kala': p.aushadha_kala,
                'anupana': p.anupana,
                'notes': p.notes
            }
            for p in prescriptions
        ]
    )

    pdf_bytes = pdf_buffer.getvalue()
    timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
    filename = f"intake_report_{consultation.id}_{timestamp}.pdf"
    object_key = f"reports/{consultation.id}/{filename}"

    s3_service.upload_file(
        file_data=pdf_bytes,
        object_key=object_key,
        content_type='application/pdf'
    )

    report = Report(
        consultation_id=consultation.id,
        patient_id=consultation.patient_id,
        report_type='intake_report',
        s3_object_key=object_key,
        original_filename=filename,
        content_type='application/pdf',
        file_size=len(pdf_bytes),
        upload_status='COMPLETED',
        processing_status='SKIPPED',
        uploaded_by=current_user.id
    )
    db.add(report)
    db.commit()
    logger.info(f"Intake report regenerated for consultation {consultation.id}: {object_key}")


# ============ Appointment Endpoints ============

@router.put("/appointments/{appointment_id}", response_model=AppointmentResponse)
async def update_appointment(
    appointment_id: UUID,
    appointment_data: AppointmentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Update appointment details (schedule meeting, update status).
    
    Only doctors can update appointments.
    """
    appointment = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appointment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found"
        )
    
    # Verify doctor is assigned to this consultation
    consultation = db.query(Consultation).filter(Consultation.id == appointment.consultation_id).first()
    doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
    if not doctor or consultation.doctor_id != doctor.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update this appointment"
        )
    
    # Update fields if provided
    for field, value in appointment_data.model_dump(exclude_unset=True).items():
        setattr(appointment, field, value)
    
    # If meeting is scheduled, update consultation status
    if appointment_data.zoom_meeting_url and appointment_data.scheduled_date:
        consultation.consultation_status = "MEETING_SCHEDULED"
        db.commit()
    
    db.commit()
    db.refresh(appointment)
    
    return appointment



# ============ Consultation Note Endpoints ============

@router.post("/consultations/{consultation_id}/notes", response_model=ConsultationNoteResponse, status_code=status.HTTP_201_CREATED)
async def create_consultation_note(
    consultation_id: UUID,
    note_data: ConsultationNoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Add consultation notes (diagnosis, medicines, advice).
    
    Only doctors can add consultation notes.
    """
    consultation = db.query(Consultation).filter(Consultation.id == consultation_id).first()
    if not consultation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation not found"
        )
    
    # Verify doctor is assigned to this consultation
    doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
    if not doctor or consultation.doctor_id != doctor.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to add notes to this consultation"
        )
    
    # Check if notes already exist
    existing_notes = db.query(ConsultationNote).filter(
        ConsultationNote.consultation_id == consultation_id
    ).first()
    
    if existing_notes:
        # Update existing notes
        for field, value in note_data.model_dump(exclude_unset=True).items():
            setattr(existing_notes, field, value)
        db.commit()
        db.refresh(existing_notes)
        return existing_notes
    else:
        # Create new notes
        note = ConsultationNote(
            consultation_id=consultation_id,
            doctor_id=doctor.id,
            diagnosis=note_data.diagnosis,
            ayurvedic_assessment=note_data.ayurvedic_assessment,
            medicines=note_data.medicines,
            lifestyle_advice=note_data.lifestyle_advice,
            diet_plan=note_data.diet_plan,
            follow_up_instructions=note_data.follow_up_instructions
        )
        db.add(note)
        db.commit()
        db.refresh(note)
        return note


@router.get("/consultations/{consultation_id}/notes", response_model=ConsultationNoteResponse)
async def get_consultation_notes(
    consultation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get consultation notes.
    
    Patients can only access notes for their own consultations.
    Doctors can access notes for consultations they are assigned to.
    """
    consultation = db.query(Consultation).filter(Consultation.id == consultation_id).first()
    if not consultation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation not found"
    )
    
    # Check authorization
    if current_user.role == "patient":
        patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
        if not patient or consultation.patient_id != patient.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access these notes"
            )
    elif current_user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
        if not doctor or consultation.doctor_id != doctor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access these notes"
            )
    
    notes = db.query(ConsultationNote).filter(
        ConsultationNote.consultation_id == consultation_id
    ).first()
    
    if not notes:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation notes not found"
        )
    
    return notes


# ============ Prescription Endpoints ============

@router.post("/consultations/{consultation_id}/prescriptions", response_model=PrescriptionResponse, status_code=status.HTTP_201_CREATED)
async def create_prescription(
    consultation_id: UUID,
    prescription_data: PrescriptionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Create a new prescription item for a consultation.
    
    Only doctors can create prescriptions for consultations they are assigned to.
    """
    consultation = db.query(Consultation).filter(Consultation.id == consultation_id).first()
    if not consultation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation not found"
        )
    
    # Verify doctor is assigned to this consultation
    doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
    if not doctor or consultation.doctor_id != doctor.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to add prescriptions to this consultation"
        )
    
    prescription = Prescription(
        consultation_id=consultation_id,
        patient_id=consultation.patient_id,
        doctor_id=doctor.id,
        name=prescription_data.name,
        aushadha_kala=prescription_data.aushadha_kala,
        anupana=prescription_data.anupana,
        notes=prescription_data.notes
    )
    
    db.add(prescription)
    db.commit()
    db.refresh(prescription)
    
    return prescription


@router.get("/consultations/{consultation_id}/prescriptions", response_model=List[PrescriptionResponse])
async def get_consultation_prescriptions(
    consultation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get all prescriptions for a consultation.
    
    Patients can only access prescriptions for their own consultations.
    Doctors can access prescriptions for consultations they are assigned to.
    """
    consultation = db.query(Consultation).filter(Consultation.id == consultation_id).first()
    if not consultation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation not found"
        )
    
    # Check authorization
    if current_user.role == "patient":
        patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
        if not patient or consultation.patient_id != patient.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access these prescriptions"
            )
    elif current_user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
        if not doctor or consultation.doctor_id != doctor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access these prescriptions"
            )
    
    prescriptions = db.query(Prescription).filter(
        Prescription.consultation_id == consultation_id
    ).order_by(Prescription.created_at.asc()).all()
    
    return prescriptions


@router.put("/prescriptions/{prescription_id}", response_model=PrescriptionResponse)
async def update_prescription(
    prescription_id: UUID,
    prescription_data: PrescriptionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Update a prescription.
    
    Only doctors can update prescriptions they created.
    """
    prescription = db.query(Prescription).filter(Prescription.id == prescription_id).first()
    if not prescription:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Prescription not found"
        )
    
    # Verify doctor is assigned to this consultation
    doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
    if not doctor or prescription.doctor_id != doctor.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update this prescription"
        )
    
    # Update fields if provided
    for field, value in prescription_data.model_dump(exclude_unset=True).items():
        setattr(prescription, field, value)
    
    db.commit()
    db.refresh(prescription)
    
    return prescription


@router.delete("/prescriptions/{prescription_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_prescription(
    prescription_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Delete a prescription.
    
    Only doctors can delete prescriptions they created.
    """
    prescription = db.query(Prescription).filter(Prescription.id == prescription_id).first()
    if not prescription:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Prescription not found"
        )
    
    # Verify doctor is assigned to this consultation
    doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
    if not doctor or prescription.doctor_id != doctor.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this prescription"
        )
    
    db.delete(prescription)
    db.commit()
    
    return None


@router.post("/consultations/{consultation_id}/prescriptions/generate-pdf", response_model=PrescriptionDocumentResponse)
async def generate_prescription_pdf(
    consultation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Generate a PDF from all prescriptions for a consultation and upload to S3.
    
    Only doctors can generate prescription PDFs for consultations they are assigned to.
    """
    try:
        consultation = db.query(Consultation).filter(Consultation.id == consultation_id).first()
        if not consultation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Consultation not found"
            )
        
        # Verify doctor is assigned to this consultation
        doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
        if not doctor or consultation.doctor_id != doctor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to generate prescription PDF for this consultation"
            )
        
        # Get patient and appointment details
        patient = db.query(Patient).filter(Patient.id == consultation.patient_id).first()
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient not found"
            )
        
        from app.models.appointment import Appointment
        appointment = db.query(Appointment).filter(Appointment.consultation_id == consultation_id).first()
        
        # Get all prescriptions for this consultation
        prescriptions = db.query(Prescription).filter(
            Prescription.consultation_id == consultation_id
        ).order_by(Prescription.created_at.asc()).all()
        
        if not prescriptions:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No prescriptions found for this consultation"
            )
        
        # Generate PDF
        consultation_date = appointment.scheduled_date.strftime('%Y-%m-%d') if appointment and appointment.scheduled_date else consultation.created_at.strftime('%Y-%m-%d')
        
        prescription_data = [
            {
                'name': p.name,
                'aushadha_kala': p.aushadha_kala,
                'anupana': p.anupana,
                'notes': p.notes
            }
            for p in prescriptions
        ]
        
        logger.info(f"Generating PDF for consultation {consultation_id} with {len(prescriptions)} prescriptions")
        
        pdf_buffer = pdf_service.generate_prescription_pdf(
            patient_name=patient.full_name,
            patient_email=patient.email,
            doctor_name=doctor.name,
            doctor_qualifications=doctor.qualifications or 'N/A',
            consultation_id=str(consultation_id),
            consultation_date=consultation_date,
            prescriptions=prescription_data
        )
        
        logger.info(f"PDF generated successfully, size: {len(pdf_buffer.getvalue())} bytes")
        
        # Upload to S3
        timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
        filename = f"prescription_{consultation_id}_{timestamp}.pdf"
        object_key = f"prescriptions/{consultation_id}/{filename}"
        
        logger.info(f"Uploading PDF to S3 with key: {object_key}")
        
        try:
            s3_service.upload_file(
                file_data=pdf_buffer.getvalue(),
                object_key=object_key,
                content_type='application/pdf'
            )
            logger.info(f"PDF uploaded successfully to S3")
        except Exception as e:
            logger.error(f"Failed to upload prescription PDF to S3: {str(e)}")
            logger.error(f"S3 Bucket Name: {settings.S3_BUCKET_NAME}")
            logger.error(f"AWS Region: {settings.AWS_REGION}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to upload prescription PDF to S3: {str(e)}. Please check S3 configuration."
            )
        
        # Create prescription document record
        prescription_document = PrescriptionDocument(
            consultation_id=consultation_id,
            patient_id=consultation.patient_id,
            doctor_id=doctor.id,
            s3_object_key=object_key,
            original_filename=filename,
            content_type='application/pdf',
            file_size=len(pdf_buffer.getvalue())
        )
        
        db.add(prescription_document)
        db.commit()
        db.refresh(prescription_document)
        
        logger.info(f"Prescription document record created: {prescription_document.id}")
        
        return prescription_document
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error generating prescription PDF: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unexpected error: {str(e)}"
        )


@router.get("/consultations/{consultation_id}/reports", response_model=List[dict])
async def get_consultation_reports(
    consultation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get all reports (doctor-uploaded documents) for a consultation.
    
    Patients can only access reports for their own consultations.
    Doctors can access reports for consultations they are assigned to.
    """
    consultation = db.query(Consultation).filter(Consultation.id == consultation_id).first()
    if not consultation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consultation not found"
        )
    
    # Check authorization
    if current_user.role == "patient":
        patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
        if not patient or consultation.patient_id != patient.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access these reports"
            )
    elif current_user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
        if not doctor or consultation.doctor_id != doctor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access these reports"
            )
    
    from app.models.report import Report
    reports = db.query(Report).filter(
        Report.consultation_id == consultation_id,
        Report.upload_status == 'COMPLETED'
    ).order_by(Report.uploaded_at.desc()).all()
    
    # Generate download URLs for each report
    result = []
    for report in reports:
        try:
            download_url = s3_service.generate_presigned_download_url(
                object_key=report.s3_object_key,
                expires_in=3600
            )
            result.append({
                **report.to_dict(),
                'download_url': download_url
            })
        except Exception as e:
            logger.error(f"Failed to generate download URL for report {report.id}: {str(e)}")
            # Still include the report even if URL generation fails
            result.append({
                **report.to_dict(),
                'download_url': None
            })
    
    return result


@router.get("/consultations/{consultation_id}/prescription-documents", response_model=List[PrescriptionDocumentResponse])
async def get_consultation_prescription_documents(
    consultation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get all prescription documents (generated PDFs) for a consultation.
    
    Patients can only view their own consultation's prescription documents.
    Doctors can only view prescription documents for consultations they are assigned to.
    """
    try:
        # Verify user has access to this consultation
        consultation = db.query(Consultation).filter(Consultation.id == consultation_id).first()
        if not consultation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Consultation not found"
            )
        
        # Check authorization
        if current_user.role == 'patient':
            from app.models.patient import Patient
            patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
            if not patient or consultation.patient_id != patient.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Not authorized to view prescription documents for this consultation"
                )
        elif current_user.role == 'doctor':
            from app.models.doctor import Doctor
            doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
            if not doctor or consultation.doctor_id != doctor.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Not authorized to view prescription documents for this consultation"
                )
        
        # Get prescription documents
        prescription_documents = db.query(PrescriptionDocument).filter(
            PrescriptionDocument.consultation_id == consultation_id
        ).order_by(PrescriptionDocument.generated_at.desc()).all()
        
        # Generate download URLs for each document
        result = []
        for doc in prescription_documents:
            try:
                download_url = s3_service.generate_presigned_download_url(
                    object_key=doc.s3_object_key,
                    expires_in=3600
                )
                result.append(PrescriptionDocumentResponse(
                    id=doc.id,
                    consultation_id=doc.consultation_id,
                    patient_id=doc.patient_id,
                    doctor_id=doc.doctor_id,
                    s3_object_key=doc.s3_object_key,
                    original_filename=doc.original_filename,
                    content_type=doc.content_type,
                    file_size=doc.file_size,
                    generated_at=doc.generated_at,
                    download_url=download_url
                ))
            except Exception as e:
                logger.error(f"Failed to generate download URL for prescription document {doc.id}: {str(e)}")
                # Still include document without download URL
                result.append(PrescriptionDocumentResponse(
                    id=doc.id,
                    consultation_id=doc.consultation_id,
                    patient_id=doc.patient_id,
                    doctor_id=doc.doctor_id,
                    s3_object_key=doc.s3_object_key,
                    original_filename=doc.original_filename,
                    content_type=doc.content_type,
                    file_size=doc.file_size,
                    generated_at=doc.generated_at,
                    download_url=None
                ))
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching prescription documents: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch prescription documents"
        )


@router.post("/consultations/{consultation_id}/send-documents")
async def send_consultation_documents(
    consultation_id: UUID,
    payload: dict = Body(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Send consultation documents (reports and prescription PDFs) to the patient via email.

    Only doctors can send documents for consultations they are assigned to.
    This endpoint downloads the selected reports and prescription PDFs from S3
    and attaches them to an email. If no selection is provided, all documents
    for the consultation are sent.
    """
    try:
        # Get consultation
        consultation = db.query(Consultation).filter(Consultation.id == consultation_id).first()
        if not consultation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Consultation not found"
            )
        
        # Verify doctor is assigned to this consultation
        doctor = db.query(Doctor).filter(Doctor.user_id == current_user.id).first()
        if not doctor or consultation.doctor_id != doctor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to send documents for this consultation"
            )
        
        # Get patient
        patient = db.query(Patient).filter(Patient.id == consultation.patient_id).first()
        if not patient:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient not found"
            )
        
        # Get patient user for email
        from app.models.user import User as UserModel
        patient_user = db.query(UserModel).filter(UserModel.id == patient.user_id).first()
        if not patient_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient user not found"
            )
        
        # Optional selection of specific documents to send
        report_ids = None
        prescription_doc_ids = None
        if isinstance(payload, dict):
            report_ids = payload.get('report_ids')
            prescription_doc_ids = payload.get('prescription_document_ids')

        # Get reports for this consultation (optionally filtered to selection)
        from app.models.report import Report
        reports_query = db.query(Report).filter(
            Report.consultation_id == consultation_id,
            Report.upload_status == 'COMPLETED'
        )
        if report_ids is not None:
            reports_query = reports_query.filter(Report.id.in_([UUID(str(r)) for r in report_ids]))
        reports = reports_query.all()

        # Get prescription documents for this consultation (optionally filtered)
        prescription_query = db.query(PrescriptionDocument).filter(
            PrescriptionDocument.consultation_id == consultation_id
        )
        if prescription_doc_ids is not None:
            prescription_query = prescription_query.filter(
                PrescriptionDocument.id.in_([UUID(str(d)) for d in prescription_doc_ids])
            )
        prescription_documents = prescription_query.all()
        
        if not reports and not prescription_documents:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No documents available to send. Please upload reports or generate prescriptions first."
            )
        
        # Download reports from S3
        report_attachments = []
        for report in reports:
            try:
                file_data = s3_service.download_file(report.s3_object_key)
                report_attachments.append({
                    'filename': report.original_filename,
                    'data': file_data
                })
            except Exception as e:
                logger.error(f"Failed to download report {report.id}: {str(e)}")
        
        # Download prescription PDFs from S3
        prescription_attachments = []
        for doc in prescription_documents:
            try:
                file_data = s3_service.download_file(doc.s3_object_key)
                prescription_attachments.append({
                    'filename': doc.original_filename,
                    'data': file_data
                })
            except Exception as e:
                logger.error(f"Failed to download prescription document {doc.id}: {str(e)}")
        
        # Get appointment details for the email (date/session)
        appointment = db.query(Appointment).filter(
            Appointment.consultation_id == consultation_id
        ).first()
        consultation_date = (
            appointment.scheduled_date.isoformat() if appointment and appointment.scheduled_date else 'To be scheduled'
        )
        session = (appointment.session if appointment and appointment.session else 'To be scheduled')

        # Send email with attachments
        message_id = ses_service.send_documents_email(
            to_email=patient_user.email,
            patient_name=patient.full_name,
            doctor_name=doctor.name,
            consultation_id=str(consultation_id),
            consultation_date=consultation_date,
            session=session,
            report_attachments=report_attachments,
            prescription_attachments=prescription_attachments
        )
        
        logger.info(f"Documents sent to patient {patient_user.email} for consultation {consultation_id}. Message ID: {message_id}")
        
        return {
            "message": "Documents sent successfully",
            "message_id": message_id,
            "reports_count": len(report_attachments),
            "prescriptions_count": len(prescription_attachments)
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error sending consultation documents: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to send documents: {str(e)}"
        )
