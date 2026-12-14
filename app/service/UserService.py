from app.dto.UserResponse import UserResponse
from app.exception.InvalidCredentialsException import InvalidCredentials
from app.repository.UserRepository import UserRepository
from app.security.passwords import verify_password


class UserService:
    def __init__(self, repository: UserRepository) -> None:
        self._repository = repository

    def authenticate(self, email: str, password: str) -> UserResponse:
        user = self._repository.get_user_by_email(email)
        valid_password = verify_password(
            password, user.password_hash if user is not None else None
        )
        if user is None or not valid_password:
            raise InvalidCredentials()
        return UserResponse.model_validate(user)
