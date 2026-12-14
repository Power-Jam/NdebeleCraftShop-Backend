import smtplib
import ssl
from collections.abc import Mapping
from email.errors import HeaderParseError
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from app.exception.MailDeliveryFailedException import MailDeliveryFailed
from app.mail.MailSettings import MailSettings

TEMPLATES_PATH = Path(__file__).resolve().parent / "templates"


class _PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._ignored = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"head", "style", "script"}:
            self._ignored += 1
        elif not self._ignored and tag in {"p", "br", "div", "h1", "h2", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"head", "style", "script"}:
            self._ignored = max(0, self._ignored - 1)
        elif not self._ignored and tag in {"p", "div", "h1", "h2", "tr"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._ignored:
            self.parts.append(data)


class MailService:
    def __init__(self, settings: MailSettings) -> None:
        self._settings = settings
        self._templates = Environment(
            loader=FileSystemLoader(TEMPLATES_PATH),
            autoescape=select_autoescape(["html", "xml"]),
            undefined=StrictUndefined,
        )

    def render_template(self, template_name: str, context: Mapping[str, object]) -> str:
        shared: dict[str, object] = {
            "site_name": self._settings.site_name,
            "site_url": str(self._settings.site_url) if self._settings.site_url else None,
            "brand_image_url": (
                str(self._settings.brand_image_url) if self._settings.brand_image_url else None
            ),
            "support_email": self._settings.support_email or self._settings.sender_email,
        }
        return self._templates.get_template(template_name).render({**shared, **context})

    def send_mail(
        self,
        to: str,
        subject: str,
        template_name: str,
        context: Mapping[str, object],
        *,
        text_body: str | None = None,
        reply_to: str | None = None,
    ) -> None:
        try:
            recipient = Address(addr_spec=to)
        except (HeaderParseError, ValueError) as exc:
            raise ValueError("Invalid recipient email address") from exc
        if not recipient.username or not recipient.domain:
            raise ValueError("A recipient email address is required")
        html = self.render_template(template_name, context)
        if text_body is None:
            parser = _PlainText()
            parser.feed(html)
            text_body = "\n".join(
                line.strip() for line in "".join(parser.parts).splitlines() if line.strip()
            )
        message = EmailMessage()
        message["From"] = Address(
            display_name=self._settings.sender_name, addr_spec=self._settings.sender_email
        )
        message["To"] = recipient
        message["Subject"] = subject
        message["Date"] = formatdate(localtime=False)
        message["Message-ID"] = make_msgid(domain=self._settings.sender_email.split("@")[1])
        if reply_to is not None:
            message["Reply-To"] = Address(addr_spec=reply_to)
        message.set_content(text_body)
        message.add_alternative(html, subtype="html")
        try:
            tls_context = ssl.create_default_context()
            if self._settings.security == "ssl":
                connection = smtplib.SMTP_SSL(
                    self._settings.host, self._settings.port,
                    timeout=self._settings.timeout, context=tls_context,
                )
            else:
                connection = smtplib.SMTP(
                    self._settings.host, self._settings.port, timeout=self._settings.timeout
                )
            with connection as server:
                server.ehlo()
                if self._settings.security == "starttls":
                    server.starttls(context=tls_context)
                    server.ehlo()
                server.login(self._settings.username, self._settings.password.get_secret_value())
                if server.send_message(message):
                    raise MailDeliveryFailed()
        except (smtplib.SMTPException, OSError) as exc:
            raise MailDeliveryFailed() from exc


@lru_cache(maxsize=1)
def get_mail_service() -> MailService:
    return MailService(MailSettings.from_env())


def send_mail(
    to: str,
    subject: str,
    template_name: str,
    context: Mapping[str, object],
    *,
    text_body: str | None = None,
    reply_to: str | None = None,
) -> None:
    get_mail_service().send_mail(
        to, subject, template_name, context, text_body=text_body, reply_to=reply_to
    )
