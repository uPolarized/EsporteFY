import re

from allauth.account.forms import ChangePasswordForm, ResetPasswordForm, SetPasswordForm
from crispy_forms.helper import FormHelper
from crispy_forms.layout import Layout
from django import forms
from django_recaptcha.fields import ReCaptchaField
from django_recaptcha.widgets import ReCaptchaV2Checkbox
from PIL import Image

from quadras.models import Quadra

from .models import Perfil

BANNER_POSITION_RE = re.compile(r'^\d{1,3}(\.\d+)?%\s+\d{1,3}(\.\d+)?%$')


def sanitize_banner_position(value):
    cleaned = (value or '').strip()
    if BANNER_POSITION_RE.match(cleaned):
        return cleaned
    return '50% 50%'


class PerfilForm(forms.ModelForm):
    class Meta:
        model = Perfil
        fields = [
            'foto',
            'banner',
            'banner_position',
            'mini_bio',
            'esportes_preferidos',
            'nivel_habilidade',
            'bairro_base',
            'idade',
            'cidade',
        ]
        labels = {
            'mini_bio': 'Sobre Mim',
            'esportes_preferidos': 'Esportes Preferidos',
            'nivel_habilidade': 'Nível de Habilidade',
            'bairro_base': 'Bairro Principal',
            'idade': 'Idade',
            'cidade': 'Cidade',
            'banner': 'Banner do Perfil',
            'banner_position': 'Posição do Banner',
        }
        widgets = {
            'banner_position': forms.HiddenInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if hasattr(field, 'choices'):
                new_choices = []
                for val, label in field.choices:
                    if val == '' or label == '---------':
                        new_choices.append((val, 'Nenhum'))
                    else:
                        new_choices.append((val, label))
                field.choices = new_choices

    def clean_banner_position(self):
        return sanitize_banner_position(self.cleaned_data.get('banner_position'))

    def clean_foto(self):
        foto = self.cleaned_data.get('foto')
        if not foto or not hasattr(foto, 'file'):
            return foto

        if foto.size > 25 * 1024 * 1024:
            raise forms.ValidationError("Imagem muito grande. Tamanho máximo: 25 MB.")

        try:
            foto.seek(0)
            img = Image.open(foto)
            img.load()
            fmt = img.format
        except Exception:
            raise forms.ValidationError(
                "Arquivo inválido ou corrompido. Envie uma imagem JPG, PNG, WEBP ou GIF."
            )
        finally:
            foto.seek(0)

        allowed_formats = {'JPEG', 'PNG', 'WEBP', 'GIF'}
        if fmt not in allowed_formats:
            raise forms.ValidationError(
                f"Formato não permitido ({fmt}). Use JPG, PNG, WEBP ou GIF."
            )

        return foto

    def clean_banner(self):
        banner = self.cleaned_data.get('banner')
        if not banner or not hasattr(banner, 'file'):
            return banner

        if banner.size > 50 * 1024 * 1024:
            raise forms.ValidationError("Banner muito grande. Tamanho máximo: 50 MB.")

        try:
            banner.seek(0)
            img = Image.open(banner)
            img.load()
            fmt = img.format
        except Exception:
            raise forms.ValidationError(
                "Arquivo inválido ou corrompido. Envie JPG, PNG, WEBP ou GIF."
            )
        finally:
            banner.seek(0)

        allowed_formats = {'JPEG', 'PNG', 'WEBP', 'GIF'}
        if fmt not in allowed_formats:
            raise forms.ValidationError(
                f"Formato não permitido ({fmt}). Use JPG, PNG, WEBP ou GIF."
            )

        return banner


class FiltroUsuarioForm(forms.Form):
    nome_usuario = forms.CharField(
        label='Buscar por nome',
        required=False,
        widget=forms.TextInput(attrs={'placeholder': 'Digite um nome de usuário...', 'class': 'form-control'}),
    )
    esporte = forms.ChoiceField(
        label='Filtrar por Esporte',
        required=False,
        choices=[('', 'Todos')] + Perfil.ESPORTES_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    nivel = forms.ChoiceField(
        label='Filtrar por Nível',
        required=False,
        choices=[('', 'Todos')] + Perfil.NIVEL_HABILIDADE_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    bairro = forms.ChoiceField(
        label='Filtrar por Bairro',
        required=False,
        choices=[('', 'Todos')] + list(Quadra.BAIRRO_CHOICES),
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if hasattr(field.widget, 'attrs'):
                classes = field.widget.attrs.get('class', '')
                if 'form-control' not in classes and 'form-select' not in classes:
                    field.widget.attrs['class'] = f"{classes} form-control".strip()


class SetPasswordCaptchaForm(SetPasswordForm):
    captcha = ReCaptchaField(
        widget=ReCaptchaV2Checkbox(attrs={
            'data-theme': 'dark',
            'data-size': 'normal',
        })
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()
        self.helper.form_tag = False
        self.helper.layout = Layout(
            'password1',
            'password2',
            'captcha',
        )


class ChangePasswordCaptchaForm(ChangePasswordForm):
    captcha = ReCaptchaField(
        widget=ReCaptchaV2Checkbox(attrs={
            'data-theme': 'dark',
            'data-size': 'normal',
        })
    )


class CustomResetPasswordForm(ResetPasswordForm):
    captcha = ReCaptchaField(
        widget=ReCaptchaV2Checkbox(attrs={
            'data-theme': 'dark',
            'data-size': 'normal',
        })
    )
