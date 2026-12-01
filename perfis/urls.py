from django.urls import path

from . import views

app_name = 'perfis'

urlpatterns = [
    path('meu/', views.MeuPerfilView.as_view(), name='meu_perfil'),
    path('usuario/<str:username>/', views.VerPerfilView.as_view(), name='ver_perfil'),
    path('editar/', views.EditarPerfilView.as_view(), name='editar_perfil'),
    path('usuarios/', views.ListaUsuariosView.as_view(), name='lista_usuarios'),
    path('aceitar/<int:solicitacao_id>/', views.aceitar_solicitacao, name='aceitar_solicitacao_alt'),
    path('recusar/<int:solicitacao_id>/', views.recusar_solicitacao, name='recusar_solicitacao_alt'),
    path('solicitacao/enviar/<int:receptor_id>/', views.enviar_solicitacao_amizade, name='enviar_solicitacao'),
    path('solicitacao/aceitar/<int:solicitacao_id>/', views.aceitar_solicitacao, name='aceitar_solicitacao'),
    path('solicitacao/recusar/<int:solicitacao_id>/', views.recusar_solicitacao, name='recusar_solicitacao'),
    path('remover-amigo/<int:user_id>/', views.remover_amigo, name='remover_amigo'),
    path('status-online/toggle/', views.toggle_online_status, name='toggle_online_status'),
    path('accounts/password/set/', views.CustomPasswordSetView.as_view(), name='account_set_password'),
    path('api/status/', views.api_check_status, name='api_check_status'),
    path('api/perfil/<int:user_id>/', views.api_perfil, name='api_perfil'),
    path('api/online-players/', views.api_online_players, name='api_online_players'),
    path('api/atividades/', views.api_atividades, name='api_atividades'),
    path('api/solicitacoes/', views.api_solicitacoes_amizade, name='api_solicitacoes_amizade'),
]
