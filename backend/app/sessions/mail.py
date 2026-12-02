"""Real SMTP email delivery for email verification and password reset codes."""

import re
import smtplib
import ssl
from email.message import EmailMessage

from app.core.errors import Problem
from app.core.settings import Settings

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class SMTPMailer:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _ensure_ready(self) -> None:
        s = self._settings
        if not s.smtp_from or not EMAIL_RE.match(s.smtp_from.strip()):
            raise Problem(
                503,
                "EMAIL_NOT_CONFIGURED",
                "Chưa cấu hình địa chỉ gửi email (AGENTSHIELD_SMTP_FROM) trong .env.",
            )
        if not s.smtp_host or (s.smtp_username and not s.smtp_password):
            raise Problem(
                503,
                "EMAIL_NOT_CONFIGURED",
                "Chưa cấu hình máy chủ SMTP gửi email trong .env.",
            )

    def send_code(self, recipient: str, code: str, purpose: str) -> None:
        self._ensure_ready()
        s = self._settings
        assert s.smtp_host is not None and s.smtp_from is not None

        label = "xác thực email" if purpose == "VERIFY" else "đặt lại mật khẩu"
        ttl_minutes = max(1, s.email_code_ttl_seconds // 60)

        message = EmailMessage()
        message["From"] = s.smtp_from.strip()
        message["To"] = recipient
        message["Subject"] = f"MoMo AgentShield — Mã {label}"
        message.set_content(
            f"Mã {label} của bạn: {code}\n\n"
            f"Mã có hiệu lực trong {ttl_minutes} phút và chỉ dùng một lần.\n"
            "Không chia sẻ mã này với bất kỳ ai. Nếu bạn không yêu cầu, hãy bỏ qua email này.\n\n"
            "MoMo AgentShield là ứng dụng mô phỏng demo, không phải email từ ví MoMo chính thức."
        )

        try:
            context = ssl.create_default_context()
            if s.smtp_security == "ssl":
                client = smtplib.SMTP_SSL(
                    s.smtp_host,
                    s.smtp_port,
                    timeout=s.smtp_timeout_seconds,
                    context=context,
                )
            else:
                client = smtplib.SMTP(
                    s.smtp_host,
                    s.smtp_port,
                    timeout=s.smtp_timeout_seconds,
                )
            with client:
                if s.smtp_security == "starttls":
                    client.starttls(context=context)
                if s.smtp_username and s.smtp_password:
                    pw = s.smtp_password.get_secret_value().replace(" ", "")
                    client.login(s.smtp_username, pw)
                client.send_message(message)
        except Problem:
            raise
        except Exception:
            raise Problem(
                503,
                "EMAIL_SEND_FAILED",
                "Chưa gửi được email. Vui lòng kiểm tra lại cấu hình SMTP trong .env hoặc thử lại.",
            ) from None
