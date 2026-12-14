import os
import smtplib
import unittest
from email.message import EmailMessage
from pathlib import Path
from typing import cast
from unittest.mock import ANY, patch

from jinja2 import TemplateNotFound, UndefinedError

from app.exception.MailConfigurationException import MailConfiguration
from app.exception.MailDeliveryFailedException import MailDeliveryFailed
from app.mail import send_mail
from app.mail.MailService import MailService
from app.mail.MailSettings import MailSettings


def settings(**changes: object) -> MailSettings:
    values: dict[str, object] = {
        "host": "smtp.example.com", "port": 587,
        "username": "shop@example.com", "password": "fake-app-password",
        "sender_email": "shop@example.com", "sender_name": "Test Shop",
    }
    values.update(changes)
    return MailSettings.model_validate(values)


class MailTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = MailService(settings())
        self.context: dict[str, object] = {
            "title": "Your request", "name": "Customer",
            "message": "We have received your request.",
        }

    def test_starttls_sends_html_and_readable_plain_text_with_correct_headers(self) -> None:
        with patch("app.mail.MailService.smtplib.SMTP", autospec=True) as smtp:
            server = smtp.return_value.__enter__.return_value
            server.send_message.return_value = {}
            self.service.send_mail(
                "customer@example.com", "Your request", "notification.html", self.context
            )
            smtp.assert_called_once_with("smtp.example.com", 587, timeout=15)
            server.starttls.assert_called_once_with(context=ANY)
            server.login.assert_called_once_with("shop@example.com", "fake-app-password")
            calls = [call[0] for call in server.method_calls]
            self.assertLess(calls.index("starttls"), calls.index("login"))
            self.assertLess(calls.index("login"), calls.index("send_message"))
            sent = server.send_message.call_args
            assert sent is not None
            message = cast(EmailMessage, sent.args[0])
            self.assertEqual(str(message["To"]), "customer@example.com")
            self.assertEqual(str(message["From"]), "Test Shop <shop@example.com>")
            self.assertEqual(str(message["Subject"]), "Your request")
            self.assertIsNotNone(message["Date"])
            self.assertIsNotNone(message["Message-ID"])
            plain = message.get_body(preferencelist=("plain",))
            html = message.get_body(preferencelist=("html",))
            assert plain is not None and html is not None
            self.assertIn("We have received your request.", plain.get_content())
            self.assertNotIn("<table", plain.get_content())
            self.assertIn("Hello Customer", html.get_content())

    def test_ssl_mode_works_with_another_provider(self) -> None:
        service = MailService(settings(host="mail.other.example", port=465, security="ssl"))
        with (
            patch("app.mail.MailService.smtplib.SMTP_SSL", autospec=True) as smtp_ssl,
            patch("app.mail.MailService.smtplib.SMTP", autospec=True) as smtp,
        ):
            server = smtp_ssl.return_value.__enter__.return_value
            server.send_message.return_value = {}
            service.send_mail("customer@example.com", "Subject", "notification.html", self.context)
            smtp_ssl.assert_called_once_with("mail.other.example", 465, timeout=15, context=ANY)
            smtp.assert_not_called()
            server.starttls.assert_not_called()
            server.login.assert_called_once()
            server.send_message.assert_called_once()

    def test_template_values_are_escaped_and_missing_variables_fail_before_connecting(self) -> None:
        context = {**self.context, "name": "<script>alert(1)</script>"}
        rendered = self.service.render_template("notification.html", context)
        self.assertIn("&lt;script&gt;", rendered)
        self.assertNotIn("<script>", rendered)
        with patch("app.mail.MailService.smtplib.SMTP") as smtp:
            with self.assertRaises(UndefinedError):
                self.service.send_mail("customer@example.com", "Subject", "notification.html", {})
            smtp.assert_not_called()

    def test_unknown_templates_and_path_traversal_fail_before_connecting(self) -> None:
        with patch("app.mail.MailService.smtplib.SMTP") as smtp:
            for template in ("missing.html", "../.env"):
                with self.assertRaises(TemplateNotFound):
                    self.service.send_mail("customer@example.com", "Subject", template, self.context)
            smtp.assert_not_called()

    def test_authentication_failure_is_reported_without_sending(self) -> None:
        with patch("app.mail.MailService.smtplib.SMTP", autospec=True) as smtp:
            server = smtp.return_value.__enter__.return_value
            server.login.side_effect = smtplib.SMTPAuthenticationError(535, b"Denied")
            with self.assertRaises(MailDeliveryFailed) as error:
                self.service.send_mail("customer@example.com", "Subject", "notification.html", self.context)
            self.assertNotIn("fake-app-password", str(error.exception))
            server.send_message.assert_not_called()

    def test_starttls_failure_does_not_fall_back_to_unencrypted_authentication(self) -> None:
        with patch("app.mail.MailService.smtplib.SMTP", autospec=True) as smtp:
            server = smtp.return_value.__enter__.return_value
            server.starttls.side_effect = smtplib.SMTPNotSupportedError("TLS unavailable")
            with self.assertRaises(MailDeliveryFailed):
                self.service.send_mail("customer@example.com", "Subject", "notification.html", self.context)
            server.login.assert_not_called()
            server.send_message.assert_not_called()

    def test_connection_errors_and_refused_recipients_are_reported(self) -> None:
        with patch("app.mail.MailService.smtplib.SMTP", side_effect=OSError("Connection failed")):
            with self.assertRaises(MailDeliveryFailed):
                self.service.send_mail("customer@example.com", "Subject", "notification.html", self.context)
        with patch("app.mail.MailService.smtplib.SMTP", autospec=True) as smtp:
            server = smtp.return_value.__enter__.return_value
            server.send_message.return_value = {"customer@example.com": (550, b"Denied")}
            with self.assertRaises(MailDeliveryFailed):
                self.service.send_mail("customer@example.com", "Subject", "notification.html", self.context)

    def test_header_injection_and_invalid_recipients_fail_before_connecting(self) -> None:
        with patch("app.mail.MailService.smtplib.SMTP") as smtp:
            with self.assertRaises(ValueError):
                self.service.send_mail(
                    "customer@example.com", "Subject\r\nBcc: other@example.com",
                    "notification.html", self.context,
                )
            with self.assertRaises(ValueError):
                self.service.send_mail("", "Subject", "notification.html", self.context)
            smtp.assert_not_called()

    def test_plain_text_override_and_reply_to(self) -> None:
        with patch("app.mail.MailService.smtplib.SMTP", autospec=True) as smtp:
            server = smtp.return_value.__enter__.return_value
            server.send_message.return_value = {}
            self.service.send_mail(
                "customer@example.com", "Subject", "notification.html", self.context,
                text_body="A custom plain text version.", reply_to="admin@example.com",
            )
            sent = server.send_message.call_args
            assert sent is not None
            message = cast(EmailMessage, sent.args[0])
            self.assertEqual(str(message["Reply-To"]), "admin@example.com")
            plain = message.get_body(preferencelist=("plain",))
            assert plain is not None
            self.assertEqual(plain.get_content().strip(), "A custom plain text version.")

    def test_easy_send_function_delegates_to_configured_service(self) -> None:
        with patch("app.mail.MailService.get_mail_service", autospec=True) as get_service:
            send_mail("customer@example.com", "Subject", "notification.html", self.context)
            get_service.return_value.send_mail.assert_called_once_with(
                "customer@example.com", "Subject", "notification.html", self.context,
                text_body=None, reply_to=None,
            )


class MailSettingsTests(unittest.TestCase):
    def test_environment_settings_and_sender_fallback(self) -> None:
        values = {
            "SMTP_USERNAME": "shop@gmail.com", "SMTP_PASSWORD": "fake-app-password",
            "SMTP_HOST": "smtp.gmail.com", "SMTP_PORT": "587", "SMTP_SECURITY": "starttls",
        }
        with (
            patch.dict(os.environ, values, clear=True),
            patch("app.mail.MailSettings.load_dotenv") as load,
        ):
            configured = MailSettings.from_env()
            self.assertEqual(configured.sender_email, "shop@gmail.com")
            self.assertEqual(configured.port, 587)
            self.assertEqual(configured.password.get_secret_value(), "fake-app-password")
            self.assertNotIn("fake-app-password", repr(configured))
            load.assert_called_once_with(
                Path(__file__).resolve().parents[1] / ".env", override=False
            )

    def test_missing_configuration_is_reported_without_connecting(self) -> None:
        with patch.dict(os.environ, {}, clear=True), patch("app.mail.MailSettings.load_dotenv"):
            with self.assertRaises(MailConfiguration) as error:
                MailSettings.from_env()
            self.assertIn("username", str(error.exception))
            self.assertIn("password", str(error.exception))

    def test_invalid_settings_errors_do_not_expose_credentials(self) -> None:
        values = {
            "SMTP_USERNAME": "shop@example.com", "SMTP_PASSWORD": "private-test-password",
            "SMTP_SECURITY": "none", "SMTP_PORT": "0",
        }
        with patch.dict(os.environ, values, clear=True), patch("app.mail.MailSettings.load_dotenv"):
            with self.assertRaises(MailConfiguration) as error:
                MailSettings.from_env()
            self.assertNotIn("private-test-password", str(error.exception))
            self.assertIn("security", str(error.exception))
            self.assertIn("port", str(error.exception))
