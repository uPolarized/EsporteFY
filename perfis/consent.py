from app.models import UserConsentLog
from app.utils import table_exists

LGPD_SESSION_VERIFIED_KEY = "_lgpd_consents_verified_uid"


def has_required_consents(user):
    if not table_exists(UserConsentLog._meta.db_table):
        return True

    required_types = [
        UserConsentLog.TYPE_TERMS,
        UserConsentLog.TYPE_PRIVACY,
    ]

    latest_by_type = {}
    rows = (
        UserConsentLog.objects.filter(user=user, consent_type__in=required_types)
        .order_by("consent_type", "-timestamp")
        .values_list("consent_type", "accepted")
    )
    for consent_type, accepted in rows:
        if consent_type not in latest_by_type:
            latest_by_type[consent_type] = accepted

    return all(bool(latest_by_type.get(consent_type)) for consent_type in required_types)
