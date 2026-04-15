from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

app_name = 'accounts'

urlpatterns = [
    path('', views.home_view, name='home'),
    path('register/', views.register_view, name='register'),
    path('profile/', views.profile_view, name='profile'),
    path('settings/', views.settings_view, name='settings'),
    path('login/', views.CustomLoginView.as_view(), name='login'),
    path('login/pending/', views.login_pending_view, name='login_pending'),
    path('login/verify/<str:uidb64>/<str:token>/<str:action>/<str:identifier>/', views.verify_login_view, name='verify_login'),
    path('setup/phone/', views.prompt_phone_view, name='prompt_phone'),
    path('check-auth/', views.check_auth_status, name='check_auth'),
    path('complete-auth/', views.complete_auth_view, name='complete_auth'),
    path('logout/', views.logout_view, name='logout'),
    path('login/resend/', views.resend_verification_view, name='resend_verification'),
]

