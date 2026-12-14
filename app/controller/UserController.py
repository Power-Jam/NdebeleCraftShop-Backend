from fastapi import APIRouter, status

from app.dependencies import CurrentAdminDep
from app.dto.UserResponse import UserResponse

router = APIRouter(tags=["Users"])


@router.get(
    "/login", response_model=UserResponse, status_code=status.HTTP_200_OK
)
def login(admin: CurrentAdminDep) -> UserResponse:
    return admin
