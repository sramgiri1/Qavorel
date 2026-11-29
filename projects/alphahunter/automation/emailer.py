"""SMTP email delivery for Qavorel automation."""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand_migration import get_env

from .types import EmailResult


REQUIRED_ENV_KEYS = [
    "recipient_env",
    "sender_env",
    "smtp_host_env",
    "smtp_port_env",
    "smtp_username_env",
    "smtp_password_env",
]

DEFAULT_MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024


class Emailer:
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self.email_config = config.get("email", {})

    def send_email(
        self,
        subject: str,
        body: str,
        attachments: list[Path] | None = None,
        *,
        dry_run: bool | None = None,
        html_body: str | None = None,
        plain_text: str | None = None,
        inline_images: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        dry = self.email_config.get("dry_run", False) if dry_run is None else dry_run
        text_body = plain_text if plain_text is not None else body
        if dry or not self.email_config.get("enabled", True):
            existing_attachments = [str(path) for path in attachments or [] if Path(path).exists()]
            existing_inline = [str(item.get("source_path")) for item in inline_images or [] if Path(str(item.get("source_path") or "")).exists()]
            return EmailResult(
                success=True,
                dry_run=True,
                sent=False,
                subject=subject,
                recipient=_email_env_value(self.email_config.get("recipient_env", ""), "dry-run"),
                attached_attachments=existing_attachments,
                inline_images=existing_inline,
                html_sent=bool(html_body),
                plain_text_fallback_included=bool(text_body),
            ).to_dict()

        missing = self.missing_environment()
        if missing:
            return EmailResult(success=False, dry_run=False, sent=False, error_message="missing SMTP environment variables", missing_environment=missing, subject=subject).to_dict()

        recipient = _email_env_value(self.email_config["recipient_env"], "")
        sender = _email_env_value(self.email_config["sender_env"], "")
        host = _email_env_value(self.email_config["smtp_host_env"], "")
        port = int(_email_env_value(self.email_config["smtp_port_env"], "0") or 0)
        username = _email_env_value(self.email_config["smtp_username_env"], "")
        password = _email_env_value(self.email_config["smtp_password_env"], "")

        message = _build_body_message(subject, sender, recipient, text_body, html_body=html_body, inline_images=inline_images)
        max_attachment_bytes = int(self.email_config.get("max_attachment_bytes", DEFAULT_MAX_ATTACHMENT_BYTES))
        warnings: list[str] = []
        skipped_attachments: list[str] = []
        attached_attachments: list[str] = []
        attached_inline_images = [str(item.get("source_path")) for item in inline_images or [] if Path(str(item.get("source_path") or "")).exists()]
        for attachment in attachments or []:
            if attachment.exists():
                size_bytes = attachment.stat().st_size
                if size_bytes > max_attachment_bytes:
                    skipped_attachments.append(str(attachment))
                    warnings.append(f"skipped oversized attachment {attachment.name} ({size_bytes} bytes)")
                    continue
                _add_file_attachment(message, attachment)
                attached_attachments.append(str(attachment))

        try:
            with smtplib.SMTP(host, port, timeout=30) as smtp:
                if self.email_config.get("use_tls", True):
                    smtp.starttls()
                smtp.login(username, password)
                smtp.send_message(message)
        except Exception as exc:
            return EmailResult(
                success=False,
                dry_run=False,
                sent=False,
                error_message=f"{type(exc).__name__}: {exc}",
                subject=subject,
                recipient=recipient,
                warnings=warnings,
                skipped_attachments=skipped_attachments,
                attached_attachments=attached_attachments,
                inline_images=attached_inline_images,
                html_sent=False,
                plain_text_fallback_included=bool(text_body),
            ).to_dict()
        return EmailResult(
            success=True,
            dry_run=False,
            sent=True,
            subject=subject,
            recipient=recipient,
            warnings=warnings,
            skipped_attachments=skipped_attachments,
            attached_attachments=attached_attachments,
            inline_images=attached_inline_images,
            html_sent=bool(html_body),
            plain_text_fallback_included=bool(text_body),
        ).to_dict()

    def send_success_report(
        self,
        subject: str,
        body: str,
        attachments: list[Path] | None = None,
        *,
        dry_run: bool | None = None,
        html_body: str | None = None,
        plain_text: str | None = None,
        inline_images: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        return self.send_email(subject, body, attachments, dry_run=dry_run, html_body=html_body, plain_text=plain_text, inline_images=inline_images)

    def send_failure_report(self, subject: str, body: str, attachments: list[Path] | None = None, *, dry_run: bool | None = None) -> dict[str, Any]:
        return self.send_email(subject, body, attachments, dry_run=dry_run)

    def missing_environment(self) -> list[str]:
        missing = []
        for key in REQUIRED_ENV_KEYS:
            env_name = self.email_config.get(key)
            if not env_name or not _email_env_value(env_name, None):
                missing.append(env_name or key)
        return missing


def _email_env_value(env_name: str, default: str | None) -> str | None:
    return get_env(env_name, default)


def _build_body_message(
    subject: str,
    sender: str | None,
    recipient: str | None,
    text_body: str,
    *,
    html_body: str | None,
    inline_images: list[dict[str, Any]] | None,
) -> EmailMessage:
    root = EmailMessage()
    root["Subject"] = subject
    root["From"] = sender or ""
    root["To"] = recipient or ""
    if not html_body:
        root.set_content(text_body)
        return root

    root.make_mixed()
    related = EmailMessage()
    related.make_related()
    alternative = EmailMessage()
    alternative.make_alternative()

    plain_part = EmailMessage()
    plain_part.set_content(text_body)
    html_part = EmailMessage()
    html_part.set_content(html_body, subtype="html")
    alternative.attach(plain_part)
    alternative.attach(html_part)
    related.attach(alternative)

    for image in inline_images or []:
        path = Path(str(image.get("source_path") or ""))
        cid = str(image.get("content_id") or "").strip("<>")
        if not path.exists() or not cid:
            continue
        maintype, subtype = _mime_parts(path)
        related.add_related(
            path.read_bytes(),
            maintype=maintype,
            subtype=subtype,
            cid=f"<{cid}>",
            filename=str(image.get("filename") or path.name),
            disposition="inline",
        )

    root.attach(related)
    return root


def _add_file_attachment(message: EmailMessage, attachment: Path) -> None:
    maintype, subtype = _mime_parts(attachment)
    if maintype == "text" and subtype == "html":
        message.add_attachment(attachment.read_bytes(), maintype=maintype, subtype=subtype, filename=attachment.name)
        return
    if maintype == "text":
        message.add_attachment(attachment.read_text(encoding="utf-8", errors="replace"), subtype=subtype, filename=attachment.name)
        return
    message.add_attachment(attachment.read_bytes(), maintype=maintype, subtype=subtype, filename=attachment.name)


def _mime_parts(path: Path) -> tuple[str, str]:
    suffix = path.suffix.lower()
    if suffix == ".png":
        return "image", "png"
    if suffix in {".jpg", ".jpeg"}:
        return "image", "jpeg"
    if suffix == ".webp":
        return "image", "webp"
    if suffix == ".md":
        return "text", "markdown"
    if suffix == ".html":
        return "text", "html"
    if suffix == ".csv":
        return "text", "csv"
    if suffix == ".json":
        return "application", "json"
    if suffix == ".pdf":
        return "application", "pdf"
    return "application", "octet-stream"
