from django import forms

from .models import DataAccessRequest, Feedback


class DataAccessRequestForm(forms.ModelForm):
    class Meta:
        model = DataAccessRequest
        fields = ["motivo"]
        widgets = {
            "motivo": forms.Textarea(
                attrs={
                    "class": "lgpd-textarea",
                    "rows": 3,
                    "placeholder": "Descreva o motivo da solicitação (opcional).",
                }
            )
        }


class FeedbackForm(forms.ModelForm):
    class Meta:
        model = Feedback
        fields = ["categoria", "assunto", "mensagem", "email_contato"]
        widgets = {
            "categoria": forms.RadioSelect,
            "assunto": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Resumo do seu feedback",
                    "maxlength": 200,
                }
            ),
            "mensagem": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 6,
                    "placeholder": "Descreva com detalhes para podermos te ajudar melhor.",
                }
            ),
            "email_contato": forms.EmailInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "seu@email.com",
                }
            ),
        }
