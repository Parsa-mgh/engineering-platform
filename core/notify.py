"""Safe, opt-in notifications for Scan2CAD revision reports.

All transports default to dry-run. Network access occurs only when explicitly
configured and dry_run is False.
"""
from __future__ import annotations

import json
import os
import smtplib
import urllib.request
from dataclasses import dataclass, field
from email.message import EmailMessage


@dataclass
class NotifyConfig:
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_pass: str = ""
    mail_from: str = ""
    mail_to: list[str] = field(default_factory=list)
    telegram_token: str = ""
    telegram_chat_id: str = ""
    webhook_url: str = ""
    dry_run: bool = True


def load_config_from_env() -> NotifyConfig:
    """Load notification settings from environment variables only."""
    recipients = [
        address.strip()
        for address in os.getenv("MAIL_TO", "").split(",")
        if address.strip()
    ]
    dry_value = os.getenv("NOTIFY_DRY_RUN", "").strip().lower()
    return NotifyConfig(
        smtp_host=os.getenv("SMTP_HOST", ""),
        smtp_port=int(os.getenv("SMTP_PORT", "587")),
        smtp_user=os.getenv("SMTP_USER", ""),
        smtp_pass=os.getenv("SMTP_PASS", ""),
        mail_from=os.getenv("MAIL_FROM", ""),
        mail_to=recipients,
        telegram_token=os.getenv("TELEGRAM_TOKEN", ""),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
        webhook_url=os.getenv("WEBHOOK_URL", ""),
        dry_run=dry_value not in ("0", "false"),
    )


def build_message(summary: dict, diff: dict, project: str, revision: str, message_type: str | None = None) -> tuple[str, str]:
    """Build a plain-text revision summary and a detailed tag-by-tag report."""
    added = int(summary.get("added", len(diff.get("added", []))))
    removed = int(summary.get("removed", len(diff.get("removed", []))))
    modified = int(summary.get("modified", len(diff.get("modified", []))))
    subject = (
        f"[P&ID] {project} rev {revision} - "
        f"{added} added / {removed} removed / {modified} modified"
    )
    lines = [
        f"Project: {project}",
        f"Revision: {revision}",
        f"Summary: {added} added, {removed} removed, {modified} modified",
        "",
    ]
    for section, title in (("added", "ADDED"), ("removed", "REMOVED")):
        lines.append(f"{title} TAGS")
        entries = diff.get(section, [])
        if not entries:
            lines.append("  (none)")
        for item in entries:
            tag = item.get("tag", item.get("text", str(item)))
            lines.append(f"  - {tag}")
        lines.append("")

    lines.append("MODIFIED TAGS")
    entries = diff.get("modified", [])
    if not entries:
        lines.append("  (none)")
    for item in entries:
        lines.append(f"  - {item.get('tag', '(unknown tag)')}")
        for field_name, values in item.get("changes", {}).items():
            if isinstance(values, (list, tuple)) and len(values) == 2:
                before, after = values
            else:
                before, after = "?", values
            lines.append(f"      {field_name}: {before} -> {after}")
    body = "\n".join(lines)
    if message_type == "review_requested":
        subject = f"[REVIEW] {subject}"
        body = f"REVIEW REQUESTED: approval is required for this revision.\\n\\n{body}"
    return subject, body


def send_email(
    cfg: NotifyConfig, subject: str, body: str,
    attachments: list[str] | None = None,
) -> bool:
    if cfg.dry_run:
        print(f"DRY-RUN email -> {', '.join(cfg.mail_to)}")
        return True

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = cfg.mail_from
    message["To"] = ", ".join(cfg.mail_to)
    message.set_content(body)
    for path in attachments or []:
        with open(path, "rb") as attachment_file:
            data = attachment_file.read()
        filename = os.path.basename(path)
        message.add_attachment(
            data, maintype="application", subtype="octet-stream",
            filename=filename,
        )

    with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port) as smtp:
        smtp.starttls()
        if cfg.smtp_user:
            smtp.login(cfg.smtp_user, cfg.smtp_pass)
        smtp.send_message(message)
    return True


def send_telegram(cfg: NotifyConfig, text: str) -> bool:
    if cfg.dry_run:
        print(f"DRY-RUN telegram -> chat {cfg.telegram_chat_id}")
        return True
    payload = json.dumps(
        {"chat_id": cfg.telegram_chat_id, "text": text}
    ).encode("utf-8")
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{cfg.telegram_token}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return 200 <= response.status < 300


def send_webhook(cfg: NotifyConfig, payload: dict) -> bool:
    if cfg.dry_run:
        print(f"DRY-RUN webhook -> {cfg.webhook_url}")
        return True
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        cfg.webhook_url, data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return 200 <= response.status < 300


def notify_all(
    cfg: NotifyConfig, summary: dict, diff: dict, project: str, revision: str,
    attachments: list[str] | None = None,
    message_type: str | None = None,
) -> dict:
    """Attempt each configured channel independently; isolate channel failures."""
    subject, body = build_message(summary, diff, project, revision, message_type=message_type)
    results = {"email": False, "telegram": False, "webhook": False}
    channels = {
        "email": bool(cfg.smtp_host and cfg.mail_from and cfg.mail_to),
        "telegram": bool(cfg.telegram_token and cfg.telegram_chat_id),
        "webhook": bool(cfg.webhook_url),
    }
    payload = {
        "subject": subject,
        "text": body,
        "project": project,
        "revision": revision,
        "summary": summary,
        "diff": diff,
    }
    if message_type == "review_requested":
        payload["type"] = "review_requested"
    senders = {
        "email": lambda: send_email(cfg, subject, body, attachments),
        "telegram": lambda: send_telegram(cfg, f"{subject}\n\n{body}"),
        "webhook": lambda: send_webhook(cfg, payload),
    }
    for channel, configured in channels.items():
        if not configured:
            continue
        try:
            results[channel] = bool(senders[channel]())
        except Exception as exc:
            print(f"Notification {channel} failed: {exc}")
    return results
