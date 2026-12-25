import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete
from sqlmodel import Session, select

from ..auth import clear_failures, create_token, hash_password, record_failure, too_many_attempts, verify_password
from ..coach.training import create_plan
from ..db import get_session
from ..deps import current_user
from ..models import (
    CoachMessage,
    DailyLog,
    Meal,
    Notification,
    PhotoData,
    ProgressPhoto,
    User,
    WeeklyCheckin,
    WorkoutPlan,
    WorkoutSession,
)
from ..schemas import ChangePasswordIn, DeleteAccountIn, ProfilePatch, PushTokenIn
from ..targets import age_band, compute_targets, is_minor

router = APIRouter(prefix="/users", tags=["users"])
log = logging.getLogger(__name__)

# Every table that holds a user's data. A new table with a user_id must be added here
# (test_delete_account_covers_every_table fails until it is).
USER_TABLES = (Meal, DailyLog, CoachMessage, Notification, WeeklyCheckin, WorkoutSession, WorkoutPlan, ProgressPhoto)


def apply_targets(user: User) -> dict:
    t = compute_targets(sex=user.sex, age=user.age, height_cm=user.height_cm, weight_kg=user.weight_kg,
                        goal=user.goal, activity_level=user.activity_level)
    user.target_kcal, user.target_protein_g = t.kcal, t.protein_g
    user.target_carbs_g, user.target_fat_g = t.carbs_g, t.fat_g
    user.target_water_ml, user.target_steps = t.water_ml, t.steps
    return {"bmr": t.bmr, "tdee": t.tdee}


def public_user(user: User) -> dict:
    """What the app is allowed to see about a user. Never includes the password hash."""
    return {**user.model_dump(exclude={"password_hash", "token_version"}), "age_band": age_band(user.age)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return public_user(user)


@router.patch("/me")
def update_me(body: ProfilePatch, user: User = Depends(current_user), session: Session = Depends(get_session)):
    data = body.model_dump(exclude_unset=True)
    recompute = data.pop("recompute_targets", False)
    if is_minor(user.age):
        data.pop("goal", None)
        data.pop("goal_weight_kg", None)
        if data.get("coach_tone") == "drill" or (user.age < 13 and "coach_tone" in data):
            data.pop("coach_tone")
    replan = any(k in data for k in ("equipment", "training_days_per_week", "experience"))
    for k, v in data.items():
        setattr(user, k, v)
    if recompute:
        apply_targets(user)
    session.add(user)
    session.commit()
    session.refresh(user)
    if replan:
        create_plan(session, user)
    session.refresh(user)
    return public_user(user)


@router.post("/me/push-token")
def push_token(body: PushTokenIn, user: User = Depends(current_user), session: Session = Depends(get_session)):
    user.push_token = body.token
    session.add(user)
    session.commit()
    return {"ok": True}


def delete_user_data(session: Session, user: User) -> None:
    """Erase the user and everything that belongs to them, in one transaction."""
    photos = session.exec(select(ProgressPhoto).where(ProgressPhoto.user_id == user.id)).all()
    for p in photos:
        if p.path:  # photos saved to disk before they moved into the database
            try:
                Path(p.path).unlink(missing_ok=True)
            except OSError:
                log.warning("could not remove old photo file %s", p.path)
    photo_ids = [p.id for p in photos]
    if photo_ids:
        session.exec(delete(PhotoData).where(PhotoData.photo_id.in_(photo_ids)))
    for table in USER_TABLES:
        session.exec(delete(table).where(table.user_id == user.id))
    if user.email:
        clear_failures(session, user.email, commit=False)  # same transaction as the rest
    session.delete(user)
    session.commit()


@router.delete("/me")
def delete_me(body: DeleteAccountIn, user: User = Depends(current_user), session: Session = Depends(get_session)):
    """Permanently delete the account and all its data (App Store guideline 5.1.1(v)).
    Asks for the password again so a phone left unlocked can't wipe someone's history."""
    if not verify_password(body.password, user.password_hash):
        # 403, not 401: the app treats 401 as "logged out" and would sign the user out.
        raise HTTPException(403, "That password isn't right.")
    delete_user_data(session, user)
    return {"deleted": True}


@router.post("/me/password")
def change_password(body: ChangePasswordIn, user: User = Depends(current_user), session: Session = Depends(get_session)):
    """Change the password and sign out every other device. Returns a fresh token for this one."""
    email = user.email or f"user:{user.id}"
    # Same 5-tries-per-15-minutes limit as login, so a stolen session can't be used to guess the password.
    if too_many_attempts(session, email):
        raise HTTPException(429, "Too many attempts. Wait 15 minutes and try again.")
    if not verify_password(body.current_password, user.password_hash):
        record_failure(session, email)
        # 403, not 401: the app treats 401 as "logged out" and would sign the user out.
        raise HTTPException(403, "Your current password isn't right.")
    if body.new_password == body.current_password:
        raise HTTPException(422, "Pick a new password that's different from the current one.")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # every token issued before now stops working
    session.add(user)
    clear_failures(session, email, commit=False)
    session.commit()
    return {"access_token": create_token(user.id, user.token_version)}


@router.post("/me/logout-all")
def logout_everywhere(user: User = Depends(current_user), session: Session = Depends(get_session)):
    """Sign out every device, this one included, by making every token issued so far stop working."""
    user.token_version += 1
    session.add(user)
    session.commit()
    return {"ok": True}
