"""Error emails that carry no member content.

Django's own error email includes the request, the URL, local variables and the
exception message, any of which can hold a members-only experience. This one is
built from a whitelist: the exception type, the view name and the code lines.
"""

import logging
import sys
import traceback

from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail

QUIET_SECONDS = 10 * 60


def view_name(request):
    match = getattr(request, "resolver_match", None)
    return match.view_name if match else "unknown view"


def code_lines(exc_info):
    frames = traceback.extract_tb(exc_info[2])
    return "\n".join(f"{f.filename}:{f.lineno} in {f.name}\n    {f.line}" for f in frames)


def send_quietly(subject, body, to):
    """Send one email. Never raises: an email must not break the request it's about."""
    try:
        send_mail(subject, body, None, [to])
    except Exception as error:  # noqa: BLE001 (see above: it never raises)
        # Not a log call, which could end up back in this module.
        print(f"Could not send an email: {type(error).__name__}", file=sys.stderr)  # noqa: T201


def notify(subject, body):
    """Email the steward, when there is an address to email."""
    if settings.ALERT_EMAIL:
        send_quietly(subject, body, settings.ALERT_EMAIL)


class AlertHandler(logging.Handler):
    # Not Handler.handleError anywhere here: it would print the log message, which holds the URL.
    def emit(self, record):
        if not (settings.ALERT_EMAIL and record.exc_info):
            return
        kind = record.exc_info[0].__name__
        where = view_name(getattr(record, "request", None))
        # One email per kind of error and place, so an outage doesn't flood the mailbox.
        if cache.add(f"alert:{kind}:{where}", True, QUIET_SECONDS):
            notify(f"Server error: {kind} in {where}", code_lines(record.exc_info))
