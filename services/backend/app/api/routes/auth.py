from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.db import get_db
from app.core.rate_limit import rate_limit
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.schemas import AuthResponse, LoginRequest, OAuthSyncRequest, RegisterRequest, UpdateSettingsRequest

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "avatar_url": user.avatar_url,
        "plan": user.plan,
        "credits": user.credits,
        "webhook_url": user.webhook_url,
        "email_notifications": user.email_notifications,
    }


@router.post("/register", response_model=AuthResponse, dependencies=[Depends(rate_limit("auth_reg", 15, 60))])
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    user = User(
        email=email,
        name=body.name or email.split("@")[0],
        password_hash=hash_password(body.password),
        plan="free",
        credits=3,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.email, user.plan)
    return AuthResponse(access_token=token, user=_serialize_user(user))


@router.post("/login", response_model=AuthResponse, dependencies=[Depends(rate_limit("auth_login", 25, 60))])
def login(body: LoginRequest, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not user.password_hash or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    token = create_access_token(user.id, user.email, user.plan)
    return AuthResponse(access_token=token, user=_serialize_user(user))


@router.post("/oauth-sync", response_model=AuthResponse)
def oauth_sync(body: OAuthSyncRequest, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    user = db.query(User).filter((User.google_id == body.google_id) | (User.email == email)).first()
    if not user:
        user = User(
            email=email,
            name=body.name or email.split("@")[0],
            google_id=body.google_id,
            avatar_url=body.avatar_url,
            plan="free",
            credits=3,
        )
        db.add(user)
    else:
        user.google_id = user.google_id or body.google_id
        if body.name and not user.name:
            user.name = body.name
        if body.avatar_url:
            user.avatar_url = body.avatar_url

    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email, user.plan)
    return AuthResponse(access_token=token, user=_serialize_user(user))


@router.get("/me")
def get_me(user: User = Depends(get_current_user)):
    return _serialize_user(user)


@router.patch("/settings")
def update_settings(
    body: UpdateSettingsRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if body.name is not None:
        user.name = body.name.strip()
    if body.webhook_url is not None:
        clean_wh = body.webhook_url.strip()
        if clean_wh and not (clean_wh.startswith("https://") or clean_wh.startswith("http://")):
            raise HTTPException(status_code=400, detail="Webhook URL must start with http:// or https://")
        user.webhook_url = clean_wh or None
    if body.email_notifications is not None:
        user.email_notifications = body.email_notifications
    db.commit()
    db.refresh(user)
    return _serialize_user(user)
