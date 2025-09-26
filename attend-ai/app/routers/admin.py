from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.db import get_session
from app.models import ClassRoom, AttendanceSession, User


router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/classes")
def create_class(name: str, code: str, created_by_user_id: int, session: Session = Depends(get_session)):
    existing = session.exec(select(ClassRoom).where(ClassRoom.code == code)).first()
    if existing:
        raise HTTPException(status_code=400, detail="Class code already exists")
    cls = ClassRoom(name=name, code=code, created_by_user_id=created_by_user_id)
    session.add(cls)
    session.commit()
    session.refresh(cls)
    return cls


@router.post("/sessions/start")
def start_session(class_code: str, code: str, subject: str | None = None, session: Session = Depends(get_session)):
    cls = session.exec(select(ClassRoom).where(ClassRoom.code == class_code)).first()
    if not cls:
        raise HTTPException(status_code=404, detail="Class not found")
    active = session.exec(select(AttendanceSession).where(AttendanceSession.class_id == cls.id, AttendanceSession.is_active == True)).first()  # noqa: E712
    if active:
        raise HTTPException(status_code=400, detail="There is already an active session for this class")
    sess = AttendanceSession(class_id=cls.id, subject=subject, code=code, is_active=True, started_at=datetime.utcnow())
    session.add(sess)
    session.commit()
    session.refresh(sess)
    return sess


@router.post("/sessions/stop")
def stop_session(code: str, session: Session = Depends(get_session)):
    sess = session.exec(select(AttendanceSession).where(AttendanceSession.code == code, AttendanceSession.is_active == True)).first()  # noqa: E712
    if not sess:
        raise HTTPException(status_code=404, detail="Active session not found")
    sess.is_active = False
    sess.ended_at = datetime.utcnow()
    session.add(sess)
    session.commit()
    session.refresh(sess)
    return sess
@router.post("/students/create")
def create_student(email: str, full_name: str, session: Session = Depends(get_session)):
    existing = session.exec(select(User).where(User.email == email)).first()
    if existing:
        return existing
    user = User(email=email, full_name=full_name, role="student", hashed_password="")
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


@router.get("/students/list")
def list_students(session: Session = Depends(get_session)):
    users = session.exec(select(User).where(User.role == "student")).all()
    return [{"id": u.id, "email": u.email, "full_name": u.full_name} for u in users]


@router.get("/sessions/active")
def list_active_sessions(class_code: str | None = None, session: Session = Depends(get_session)):
    query = select(AttendanceSession).where(AttendanceSession.is_active == True)  # noqa: E712
    if class_code:
        cls = session.exec(select(ClassRoom).where(ClassRoom.code == class_code)).first()
        if not cls:
            return []
        query = query.where(AttendanceSession.class_id == cls.id)
    return session.exec(query).all()


