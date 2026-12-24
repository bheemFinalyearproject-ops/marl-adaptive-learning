from django.urls import path
from . import views

urlpatterns = [
    path("health/", views.health_check, name="health"),
    path("login/", views.auth_login_view, name="login"),
    path("register/", views.auth_register_view, name="register"),
    path("logout/", views.auth_logout_view, name="logout"),
    path("", views.dashboard_page, name="dashboard"),

    # REST APIs
    path("api/dashboard/", views.api_dashboard, name="api_dashboard"),
    path("api/subjects/", views.api_subjects, name="api_subjects"),
    path("api/quiz/next/", views.api_next_quiz, name="api_next_quiz"),
    path("api/quiz/submit/", views.api_submit_quiz, name="api_submit_quiz"),
    path("api/pods/", views.api_pods, name="api_pods"),
    path("api/pods/<int:pod_id>/message/", views.api_pod_message, name="api_pod_message"),
    path("api/pods/rebalance/", views.api_pods_rebalance, name="api_pods_rebalance"),
    path("api/marl/lab/", views.api_marl_lab, name="api_marl_lab"),
    path("api/marl/simulate/", views.api_marl_simulate, name="api_marl_simulate"),
    path("api/reports/", views.api_reports, name="api_reports"),
    path("api/reports/export/", views.api_export_csv, name="api_export_csv"),
    path("api/tutor/overview/", views.api_tutor_overview, name="api_tutor_overview"),
    path("api/admin/overview/", views.api_admin_overview, name="api_admin_overview"),
    path("api/admin/config/", views.api_admin_config, name="api_admin_config"),
    path("api/admin/users/<int:user_id>/role/", views.api_admin_user_role, name="api_admin_user_role"),
    path("api/profile/", views.api_update_profile, name="api_update_profile"),
]
