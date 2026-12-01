from django.db import migrations, models


def normalizar_bairros(apps, schema_editor):
    Quadra = apps.get_model('quadras', 'Quadra')
    Quadra.objects.filter(bairro='itaipuaçu').update(bairro='itaipuacu')


class Migration(migrations.Migration):

    dependencies = [
        ('quadras', '0005_quadra_fonte_alter_quadra_bairro'),
    ]

    operations = [
        migrations.RunPython(normalizar_bairros, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='quadra',
            name='bairro',
            field=models.CharField(
                choices=[
                    ('flamengo', 'Flamengo'),
                    ('centro', 'Centro'),
                    ('sao_jose', 'São José do Imbassaí'),
                    ('itaipuacu', 'Itaipuaçu'),
                    ('itaocaia', 'Itaocaia Valley'),
                    ('parque_nanci', 'Parque Nanci'),
                    ('guaratiba', 'Guaratiba'),
                    ('barroco', 'Barroco'),
                    ('caxito', 'Caxito'),
                    ('mumbuca', 'Mumbuca'),
                    ('bananal', 'Bananal'),
                    ('inoã', 'Inoã'),
                    ('itapeba', 'Itapeba'),
                    ('caju', 'Caju'),
                ],
                max_length=50,
                verbose_name='Bairro',
            ),
        ),
    ]
