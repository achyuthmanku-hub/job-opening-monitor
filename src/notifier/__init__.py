import html as html_lib
import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional
from urllib.parse import urlparse, urlunparse

from ..models import JobPosting
from ..scrapers.workday import public_job_url

_DOUBLE_HYPHEN = re.compile(r"-{2,}")


def email_href(url: str, source: str = "") -> str:
    """Make a URL safe to put in email so clients do not truncate the link.

    Workday slugs replace punctuation with ``--``. Gmail and Apple Mail treat
    that as the end of an auto-linked URL, so the clickable href 404s. Encoding
    the dashes keeps the full path in both HTML hrefs and the plain-text part.
    Workday still serves the same job page for ``%2D%2D``.

    Also inserts the career-site slug when a stored Workday URL is the CXS
    ``/job/...`` path (those 404 without ``/{site}``).
    """
    if not url:
        return url
    if "myworkdayjobs.com" in url and (source or "").startswith("workday:"):
        rest = source.split(":", 1)[1]
        site = rest.split("/", 1)[1] if "/" in rest else rest
        parsed = urlparse(url)
        host = f"{parsed.scheme}://{parsed.netloc}"
        url = public_job_url(host, site, parsed.path or "/")
    parsed = urlparse(url)
    if not parsed.path:
        return url
    encoded_path = _DOUBLE_HYPHEN.sub(lambda match: "%2D" * len(match.group(0)), parsed.path)
    return urlunparse(parsed._replace(path=encoded_path))


def _plain_body(jobs: list[JobPosting]) -> str:
    lines = []
    for job in jobs:
        location = f" — {job.location}" if job.location else ""
        href = email_href(job.url, job.source)
        lines.append(
            f"• {job.company}: {job.title}{location}\n"
            f"  Source: {job.source}\n"
            f"  Apply: <{href}>\n"
        )
    return "New job postings detected:\n\n" + "\n".join(lines)


def _html_body(jobs: list[JobPosting]) -> str:
    cards = []
    for job in jobs:
        href = html_lib.escape(email_href(job.url, job.source), quote=True)
        title = html_lib.escape(job.title)
        company = html_lib.escape(job.company)
        location = html_lib.escape(job.location) if job.location else ""
        source = html_lib.escape(job.source) if job.source else ""
        meta = " · ".join(part for part in (location, source) if part)
        visible_url = html_lib.escape(email_href(job.url, job.source))
        cards.append(
            "<div style=\"border:1px solid #e4e7eb;border-radius:8px;padding:16px;margin-bottom:12px;\">"
            f"<div style=\"font-size:15px;font-weight:600;\">"
            f"<a href=\"{href}\" style=\"color:#2563eb;text-decoration:none;\">{title}</a></div>"
            f"<div style=\"margin-top:4px;font-size:14px;color:#3e4c59;\">{company}</div>"
            f"<div style=\"margin-top:2px;font-size:13px;color:#7b8794;\">{meta}</div>"
            f"<div style=\"margin-top:8px;font-size:12px;word-break:break-all;\">"
            f"<a href=\"{href}\" style=\"color:#2563eb;\">{visible_url}</a></div>"
            "</div>"
        )
    count = len(jobs)
    plural = "" if count == 1 else "s"
    return (
        "<html><body style=\"margin:0;padding:24px;background:#f6f7f9;"
        "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif;"
        "color:#1f2933;\">"
        "<div style=\"max-width:640px;margin:0 auto;background:#ffffff;border-radius:12px;padding:32px;\">"
        f"<h1 style=\"margin:0 0 16px;font-size:20px;font-weight:600;\">{count} new job opening{plural}</h1>"
        + "".join(cards)
        + "<p style=\"margin:24px 0 0;font-size:12px;color:#9aa5b1;\">"
        "Click the job title — the full Workday URL is in the link, not inferred from the text."
        "</p></div></body></html>"
    )


def send_email(
    jobs: list[JobPosting], smtp_config: dict, subject: Optional[str] = None
) -> None:
    if not jobs:
        return

    required = ("host", "port", "user", "password", "notify_email")
    missing = [key for key in required if not smtp_config.get(key)]
    if missing:
        raise ValueError(
            "Email notification is not configured. Set SMTP_* and NOTIFY_EMAIL in .env"
        )

    subject = subject or f"New job openings ({len(jobs)})"
    msg = MIMEMultipart("alternative")
    msg["From"] = smtp_config["user"]
    msg["To"] = smtp_config["notify_email"]
    msg["Subject"] = subject
    msg.attach(MIMEText(_plain_body(jobs), "plain", "utf-8"))
    msg.attach(MIMEText(_html_body(jobs), "html", "utf-8"))

    with smtplib.SMTP(smtp_config["host"], smtp_config["port"]) as server:
        server.starttls()
        server.login(smtp_config["user"], smtp_config["password"])
        server.send_message(msg)
