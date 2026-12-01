import os

from allauth.socialaccount.models import SocialApp
from django.contrib.sites.models import Site

PLACEHOLDER_VALUES = {
    '',
    'seu_client_id_google',
    'seu_client_secret_google',
    'seu_secret_aqui',
}


def run():
    site, _ = Site.objects.get_or_create(
        pk=1,
        defaults={'domain': 'localhost:8000', 'name': 'EsporteFY'},
    )

    client_id = (os.getenv('GOOGLE_CLIENT_ID') or '').strip()
    secret = (os.getenv('GOOGLE_CLIENT_SECRET') or '').strip()

    if client_id in PLACEHOLDER_VALUES or secret in PLACEHOLDER_VALUES:
        print(
            'Aviso: GOOGLE_CLIENT_ID e/ou GOOGLE_CLIENT_SECRET não definidos no ambiente; '
            'SocialApp Google ignorada.'
        )
        return {
            'created': False,
            'configured': False,
            'site_domain': site.domain,
            'total_social_apps': SocialApp.objects.count(),
        }

    app, created = SocialApp.objects.update_or_create(
        provider='google',
        defaults={
            'name': 'Google',
            'client_id': client_id,
            'secret': secret,
        },
    )

    app.sites.add(site)

    return {
        'created': created,
        'configured': True,
        'site_domain': site.domain,
        'total_social_apps': SocialApp.objects.count(),
    }
