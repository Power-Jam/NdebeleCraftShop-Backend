import os
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, SecretStr, ValidationError

from app.exception.MailConfigurationException import MailConfiguration


class MailSettings(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    host: str = Field(default="smtp.gmail.com", min_length=1)
    port: int = Field(default=587, ge=1, le=65535)
    username: str = Field(min_length=1)
    password: SecretStr = Field(min_length=1)
    sender_email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    sender_name: str = "Ndebele Craft Shop"
    security: Literal["starttls", "ssl"] = "starttls"
    timeout: float = Field(default=15, gt=0, le=120)
    site_name: str = Field(default="Ndebele Craft Shop", min_length=1)
    site_url: HttpUrl | None = None
    brand_image_url: HttpUrl | None = None
    support_email: str | None = Field(default=None, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

    @classmethod
    def from_env(cls) -> "MailSettings":
        load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)
        username = os.getenv("SMTP_USERNAME", "")
        try:
            return cls.model_validate({
                "host": os.getenv("SMTP_HOST", "smtp.gmail.com"),
                "port": os.getenv("SMTP_PORT", "587"),
                "username": username,
                "password": os.getenv("SMTP_PASSWORD", ""),
                "sender_email": os.getenv("MAIL_FROM") or username,
                "sender_name": os.getenv("MAIL_FROM_NAME", "Ndebele Craft Shop"),
                "security": os.getenv("SMTP_SECURITY", "starttls"),
                "timeout": os.getenv("SMTP_TIMEOUT", "15"),
                "site_name": os.getenv("MAIL_SITE_NAME", "Ndebele Craft Shop"),
                "site_url": os.getenv("MAIL_SITE_URL") or None,
                "brand_image_url": os.getenv("MAIL_BRAND_IMAGE_URL") or None,
                "support_email": os.getenv("MAIL_SUPPORT_EMAIL") or None,
            })
        except ValidationError as exc:
            fields = ", ".join(str(error["loc"][0]) for error in exc.errors())
            raise MailConfiguration("Missing or invalid mail settings: " + fields) from None
