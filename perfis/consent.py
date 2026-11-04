from app.models import UserConsentLog
from app.utils import table_exists


def has_required_consents(user):
    if not table_exists(UserConsentLog._meta.db_table):
        return True

    required_types = [
        UserConsentLog.TYPE_TERMS,
        UserConsentLog.TYPE_PRIVACY,
    ]

    latest_by_type = {}
    logs = (
        UserConsentLog.objects.filter(user=user, consent_type__in=required_types)
        .order_by("consent_type", "-timestamp")
    )
    for log in logs:
        if log.consent_type not in latest_by_type:
            latest_by_type[log.consent_type] = log

    return all(
        latest_by_type.get(consent_type) and latest_by_type[consent_type].accepted
        for consent_type in required_types
    )
