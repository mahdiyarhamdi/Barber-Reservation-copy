"""
Email service for sending SMTP emails with attachments.
"""
import smtplib
from email.message import EmailMessage
from typing import Optional, List, Tuple
import logging

from app.core.settings import settings

logger = logging.getLogger(__name__)


def send_email(
    *,
    to: str,
    subject: str,
    body: str,
    attachments: Optional[List[Tuple[str, str, bytes]]] = None
) -> None:
    """
    Send email via SMTP.
    
    Args:
        to: Recipient email address
        subject: Email subject
        body: Email body (plain text)
        attachments: List of (filename, mime_type, content_bytes) tuples
        
    Raises:
        Exception: If email sending fails
    """
    # Create message
    msg = EmailMessage()
    msg['From'] = settings.email_from
    msg['To'] = to
    msg['Subject'] = subject
    msg.set_content(body, charset='utf-8')
    
    # Add attachments if provided
    if attachments:
        for filename, mime_type, content_bytes in attachments:
            # Parse mime type
            maintype, subtype = mime_type.split('/', 1) if '/' in mime_type else (mime_type, 'octet-stream')
            msg.add_attachment(
                content_bytes,
                maintype=maintype,
                subtype=subtype,
                filename=filename
            )
    
    # Send email
    smtp_class = smtplib.SMTP_SSL if settings.email_use_ssl else smtplib.SMTP
    
    with smtp_class(settings.email_host, settings.email_port) as server:
        if settings.email_use_tls and not settings.email_use_ssl:
            server.starttls()
        
        if settings.email_user and settings.email_pass:
            server.login(settings.email_user, settings.email_pass)
        
        server.send_message(msg)
    
    logger.info(f"Email sent successfully to {to} with subject: {subject}")
