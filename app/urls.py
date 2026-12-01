from django.urls import path

from .views import (
    FeedDashboardMetricsView,
    FeedbackView,
    FeedMatchesRegionView,
    FeedView,
    HomeView,
    LgpdCancelAccountDeletionView,
    LgpdConfirmAccountDeletionView,
    LgpdDownloadDataExportView,
    LgpdHubView,
    LgpdRequestAccountDeletionView,
    LgpdRequestDataAccessView,
    LgpdUpdateConsentView,
    ResendVerificationView,
    TwoFactorLoginVerifyView,
    csp_report_view,
)

urlpatterns = [
    path('', HomeView.as_view(), name='home'),
    path('accounts/2fa/verificar/', TwoFactorLoginVerifyView.as_view(), name='account_2fa_verify'),
    path('security/csp-report/', csp_report_view, name='csp_report'),
    path('feed/', FeedView.as_view(), name='feed'),
    path('feed/dashboard-metrics/', FeedDashboardMetricsView.as_view(), name='feed_dashboard_metrics'),
    path('feed/matches-region/', FeedMatchesRegionView.as_view(), name='feed_matches_region'),
    path('suporte/', FeedbackView.as_view(), name='feedback'),
    path('resend-verification/', ResendVerificationView.as_view(), name='resend_verification'),
    path('lgpd/', LgpdHubView.as_view(), name='lgpd_hub'),
    path('lgpd/meus-dados/solicitar/', LgpdRequestDataAccessView.as_view(), name='lgpd_request_data_access'),
    path('lgpd/meus-dados/<int:request_id>/download/', LgpdDownloadDataExportView.as_view(), name='lgpd_download_data_export'),
    path('lgpd/consentimento/atualizar/', LgpdUpdateConsentView.as_view(), name='lgpd_update_consent'),
    path('lgpd/excluir-conta/solicitar/', LgpdRequestAccountDeletionView.as_view(), name='lgpd_request_account_deletion'),
    path('lgpd/excluir-conta/cancelar/<int:request_id>/', LgpdCancelAccountDeletionView.as_view(), name='lgpd_cancel_account_deletion'),
    path('lgpd/excluir-conta/confirmar/<str:token>/', LgpdConfirmAccountDeletionView.as_view(), name='lgpd_confirm_account_deletion'),
]
