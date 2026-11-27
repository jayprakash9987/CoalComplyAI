from django.urls import path
from . import admin_api_views, api_views, auth_api_views, views

urlpatterns = [
    path("api/admin/users/", admin_api_views.admin_users_api, name="api_admin_users"),
    path("api/admin/users/<int:profile_id>/", admin_api_views.admin_user_action_api,
         name="api_admin_user_action"),
    path("", views.dashboard_view, name="dashboard"),
    path("governance/", views.governance_view, name="governance"),
    path("risk-analytics/", views.risk_analytics_view, name="risk_analytics"),
    path("copilot/", views.copilot_view, name="copilot"),
    path("api/auth/register/", auth_api_views.api_register, name="api_auth_register"),
    path("api/auth/login/", auth_api_views.api_login, name="api_auth_login"),
    path("api/auth/logout/", auth_api_views.api_logout, name="api_auth_logout"),
    path("api/auth/session/", auth_api_views.api_auth_session, name="api_auth_session"),
    path("api/dashboard-summary/", api_views.dashboard_summary_api, name="api_dashboard_summary"),
    path("api/telemetry/", api_views.telemetry_api, name="api_telemetry"),
    path("api/alerts/", api_views.alerts_list_api, name="api_alerts"),
    path("api/alerts/<int:pk>/action/", api_views.alert_action_api, name="api_alert_action"),
    path("api/checklist/", api_views.checklist_list_api, name="api_checklist"),
    path("api/checklist/<int:pk>/toggle/", api_views.checklist_toggle_api, name="api_checklist_toggle"),
    path("api/anomalies/", api_views.anomalies_list_api, name="api_anomalies"),
    path("api/simulate-spike/", api_views.simulate_spike_api, name="api_simulate_spike"),
    path("api/copilot/history/", api_views.copilot_history_api, name="api_copilot_history"),
    path("api/copilot/chat/", api_views.copilot_chat_api, name="api_copilot_chat"),
    path("api/copilot/clear/", api_views.copilot_clear_api, name="api_copilot_clear"),
]
