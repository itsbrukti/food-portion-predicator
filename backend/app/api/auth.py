"""
Auth routes
"""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from ..database import get_db
from ..models.db_models import User
from ..models.schemas import TokenResponse, UserCreate, UserResponse, AccountUpdate
from ..services.auth_service import (
    verify_password, hash_password, create_access_token,
    get_current_user, require_admin
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(
        User.username == form.username, User.is_active == True
    ).first()
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    token = create_access_token({"sub": user.username, "role": user.role})
    return TokenResponse(access_token=token, user_role=user.role)


@router.post("/register", response_model=UserResponse, status_code=201)
def register(payload: UserCreate, db: Session = Depends(get_db),
             _admin=Depends(require_admin)):
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(400, "Username already exists")
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(400, "Email already registered")
    user = User(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.put("/account", response_model=TokenResponse)
def update_account(
    payload: AccountUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update the signed-in administrator's username and/or password."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only administrators can update this account")
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    duplicate = db.query(User).filter(
        User.username == payload.username, User.id != current_user.id
    ).first()
    if duplicate:
        raise HTTPException(status_code=409, detail="That username is already in use")
    current_user.username = payload.username
    if payload.new_password:
        current_user.password_hash = hash_password(payload.new_password)
    db.commit()
    token = create_access_token({"sub": current_user.username, "role": current_user.role})
    return TokenResponse(access_token=token, user_role=current_user.role)
