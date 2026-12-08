from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from app.service.UserService import UserService

router = APIRouter()
security = HTTPBasic()  # makes the browser show its own username/password prompt
user_service = UserService()


def require_login(credentials: HTTPBasicCredentials = Depends(security)) -> str:
    if not user_service.check_credentials(credentials.username, credentials.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username


@router.get("/login")
def login(username: str = Depends(require_login)):
    return {"message": f"Welcome, {username}! Credentials match."}
