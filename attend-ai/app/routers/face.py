from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, Header
from sqlmodel import Session, select
import numpy as np

from app.db import get_session
from app.models import User, AttendanceSession, Attendance
from app.services.face import compute_face_embedding, cosine_similarity
from app.notifications import notify_user


router = APIRouter(prefix="/face", tags=["face"]) 


@router.post("/enroll")
async def enroll(user_id: int = Form(...), file: UploadFile = File(...), session: Session = Depends(get_session)):
    data = await file.read()
    emb = compute_face_embedding(data)
    if emb is None:
        raise HTTPException(status_code=400, detail="No face detected")
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.face_embedding = emb.tolist()
    session.add(user)
    session.commit()
    return {"message": "enrolled"}


@router.post("/verify-and-mark")
async def verify_and_mark(code: str = Form(...), user_id: int = Form(...), file: UploadFile = File(...), session: Session = Depends(get_session)):
    data = await file.read()
    emb = compute_face_embedding(data)
    if emb is None:
        raise HTTPException(status_code=400, detail="No face detected")
    user = session.get(User, user_id)
    if not user or not user.face_embedding:
        raise HTTPException(status_code=400, detail="User not enrolled")
    user_emb = np.array(user.face_embedding, dtype=np.float32)
    sim = cosine_similarity(emb, user_emb)
    if sim < 0.35:  # conservative threshold for demo
        raise HTTPException(status_code=401, detail="Face mismatch")
    sess = session.exec(select(AttendanceSession).where(AttendanceSession.code == code, AttendanceSession.is_active == True)).first()  # noqa: E712
    if not sess:
        raise HTTPException(status_code=404, detail="Active session not found")
    existing = session.exec(select(Attendance).where(Attendance.session_id == sess.id, Attendance.user_id == user_id)).first()
    if existing:
        return {"message": "Already marked present"}
    att = Attendance(session_id=sess.id, user_id=user_id, status="present")
    session.add(att)
    session.commit()
    # Notify student via websocket
    try:
        await notify_user(user_id, f"Attendance marked for session {sess.code}")
    except Exception:
        pass
    return {"message": "Marked present", "similarity": sim}


@router.post("/auto-identify-and-mark")
async def auto_identify_and_mark(code: str = Form(...), file: UploadFile = File(...), session: Session = Depends(get_session), x_admin_key: str | None = Header(default=None)):
    import os
    admin_key = os.getenv("ADMIN_KEY")
    if admin_key and (x_admin_key is None or x_admin_key != admin_key):
        raise HTTPException(status_code=403, detail="Forbidden")
    data = await file.read()
    emb = compute_face_embedding(data)
    if emb is None:
        raise HTTPException(status_code=400, detail="No face detected")
    sess = session.exec(select(AttendanceSession).where(AttendanceSession.code == code, AttendanceSession.is_active == True)).first()  # noqa: E712
    if not sess:
        raise HTTPException(status_code=404, detail="Active session not found")
    # Find best-matching enrolled user
    users = session.exec(select(User).where(User.face_embedding.is_not(None))).all()
    import numpy as np
    best_user_id = None
    best_sim = -1.0
    for u in users:
        try:
            uemb = np.array(u.face_embedding, dtype=np.float32)
            s = cosine_similarity(emb, uemb)
            if s > best_sim:
                best_sim = s
                best_user_id = u.id
        except Exception:
            continue
    if best_user_id is None or best_sim < 0.35:
        raise HTTPException(status_code=401, detail="No matching enrolled user")
    # Mark attendance if not already
    existing = session.exec(select(Attendance).where(Attendance.session_id == sess.id, Attendance.user_id == best_user_id)).first()
    if existing:
        return {"message": "Already marked", "user_id": best_user_id, "similarity": best_sim}
    att = Attendance(session_id=sess.id, user_id=best_user_id, status="present")
    session.add(att)
    session.commit()
    try:
        await notify_user(best_user_id, f"Attendance marked for session {sess.code}")
    except Exception:
        pass
    return {"message": "Marked present", "user_id": best_user_id, "similarity": best_sim}


