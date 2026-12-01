import os

from allauth.socialaccount.models import SocialApp
from django.contrib.sites.models import Site

PLACEHOLDER_VALUES = {
    '',
    'seu_client_id_github',
    'seu_client_secret_github',
    'seu_secret_aqui',
}


def run():
    site, _ = Site.objects.get_or_create(
        pk=1,
        defaults={'domain': 'localhost:8000', 'name': 'EsporteFY'},
    )

    client_id = (os.getenv('GITHUB_CLIENT_ID') or '').strip()
    secret = (os.getenv('GITHUB_CLIENT_SECRET') or '').strip()

    if client_id in PLACEHOLDER_VALUES or secret in PLACEHOLDER_VALUES:
        print(
            'Aviso: GITHUB_CLIENT_ID e/ou GITHUB_CLIENT_SECRET não definidos no ambiente; '
            'SocialApp GitHub ignorada.'
        )
        return {
            'created': False,
            'configured': False,
            'site_domain': site.domain,
            'total_social_apps': SocialApp.objects.count(),
        }

    app, created = SocialApp.objects.update_or_create(
        provider='github',
        defaults={
            'name': 'GitHub',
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
