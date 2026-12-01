from django.core.management.base import BaseCommand
from django.db import transaction

from ...models import Esporte

ESPORTES = [
    "Futebol",
    "Futsal",
    "Basquete",
    "Vôlei",
    "Tênis",
    "Handebol",
    "Queimada",
]


class Command(BaseCommand):
    help = "Popula o banco com esportes básicos (seed)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--sync",
            action="store_true",
            help="Remove esportes antigos e sincroniza apenas com os listados.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options["sync"]:
            self.stdout.write(self.style.WARNING("Limpando esportes antigos..."))
            Esporte.objects.all().delete()

        created, skipped = 0, 0
        for nome in ESPORTES:
            nome = nome.strip()
            if not Esporte.objects.filter(nome__iexact=nome).exists():
                Esporte.objects.create(nome=nome)
                created += 1
            else:
                skipped += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed de esportes finalizado. Criados: {created} | Já existiam: {skipped}"
            )
        )
