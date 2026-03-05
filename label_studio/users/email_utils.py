"""This file and its contents are licensed under the Apache License 2.0. Please see the NOTICE for copyright information and LICENSE for a copy of the license.
"""
import logging
import os
import ssl
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from django.core.mail import send_mail
from django.conf import settings

logger = logging.getLogger(__name__)


def send_email_smtp(email: str, code: str) -> bool:
    """
    使用 SMTP 发送验证码邮件
    优先使用 Django 的邮件后端，如果失败则回退到直接使用 smtplib
    """
    try:
        smtp_user = os.getenv("SMTP_USER", "").strip()
        smtp_pass = os.getenv("SMTP_PASS", "").strip()

        # 使用 ERROR 级别确保日志可见
        logger.error("[EMAIL] Attempting to send verification code to %s", email)
        logger.error("[EMAIL] SMTP_USER: %s", smtp_user)

        if not smtp_user or not smtp_pass:
            logger.error("[EMAIL] SMTP_USER or SMTP_PASS not configured")
            return False

        if '@' not in smtp_user:
            logger.error("[EMAIL] SMTP_USER missing @ symbol: %s", smtp_user)
            return False

        # 邮件内容
        subject = "Label Studio 注册验证码"
        body = (
            f"您好！\n\n"
            f"您的 Label Studio 注册验证码是：{code}\n\n"
            f"验证码有效期为 5 分钟，请勿泄露给他人。\n\n"
            f"Label Studio Team"
        )

        # 直接使用 smtplib 发送（更可靠）
        logger.error("[EMAIL] Using direct SMTP method")
        result = _send_email_direct_smtp(email, code, smtp_user, smtp_pass)

        if result:
            logger.error("[EMAIL] ✓ Email sent successfully to %s", email)
        else:
            logger.error("[EMAIL] ✗ Email sending failed to %s", email)

        return result

    except Exception as e:
        logger.error("[EMAIL] Unexpected error: %s", e, exc_info=True)
        return False


def _send_email_direct_smtp(email: str, code: str, smtp_user: str, smtp_pass: str) -> bool:
    """直接使用 smtplib 发送邮件"""
    try:
        smtp_host = os.getenv("SMTP_HOST", "smtp.qq.com").strip()
        smtp_port = int(os.getenv("SMTP_PORT", "465"))

        logger.error("[EMAIL] Connecting to %s:%s", smtp_host, smtp_port)

        # 构造邮件
        msg = MIMEMultipart()
        msg["From"] = smtp_user
        msg["To"] = email
        msg["Subject"] = "Label Studio 注册验证码"

        body = (
            f"您好！\n\n"
            f"您的 Label Studio 注册验证码是：{code}\n\n"
            f"验证码有效期为 5 分钟，请勿泄露给他人。\n\n"
            f"Label Studio Team"
        )
        msg.attach(MIMEText(body, "plain", "utf-8"))

        # 使用 SSL 连接
        context = ssl._create_unverified_context()
        server = smtplib.SMTP_SSL(smtp_host, smtp_port, context=context, timeout=30)
        logger.error("[EMAIL] Connected to SMTP server")

        try:
            # 登录
            logger.error("[EMAIL] Logging in as %s", smtp_user)
            server.login(smtp_user, smtp_pass)
            logger.error("[EMAIL] Login successful")

            # 发送邮件
            logger.error("[EMAIL] Sending message to %s", email)
            server.send_message(msg)
            logger.error("[EMAIL] Message sent successfully")

            return True
        finally:
            # 确保连接被正确关闭
            try:
                server.quit()
            except Exception:
                try:
                    server.close()
                except Exception:
                    pass

    except smtplib.SMTPAuthenticationError as e:
        logger.error("[EMAIL] SMTP authentication failed: %s", e)
        return False
    except smtplib.SMTPException as e:
        logger.error("[EMAIL] SMTP error: %s", e)
        return False
    except Exception as e:
        logger.error("[EMAIL] Direct SMTP error: %s", e, exc_info=True)
        return False
