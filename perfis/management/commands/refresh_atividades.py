from django.core.management.base import BaseCommand

from social.models import Atividade


class Command(BaseCommand):
    help = 'Verifica todas as atividades para garantir que get_descricao_formatada() funciona corretamente.'

    def handle(self, *args, **options):
        atividades = Atividade.objects.all().order_by('-timestamp')
        total = atividades.count()

        self.stdout.write(self.style.SUCCESS(f'\nVerificando {total} atividades...'))

        com_objeto = 0
        sem_objeto = 0

        for a in atividades:
            obj = a.get_objeto()
            desc = a.get_descricao_formatada()

            if obj is not None:
                com_objeto += 1
            else:
                sem_objeto += 1

            if com_objeto + sem_objeto <= 20:
                status = '[OK]' if obj is not None else '[SEM ALVO]'
                self.stdout.write(f'{status} ID={a.id} | {desc} | verbo={a.verbo} | obj={obj}')

        self.stdout.write(self.style.SUCCESS(f'\nCom objeto: {com_objeto}'))
        self.stdout.write(self.style.WARNING(f'Sem objeto: {sem_objeto}'))
        self.stdout.write(self.style.SUCCESS('\nVerificação concluída!'))
