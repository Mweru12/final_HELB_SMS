from django.urls import path
from . import views

app_name = 'budget_items'

urlpatterns = [
    path('budget/', views.budget_plan_view, name='budget'),
    path('list/', views.budget_item_list_view, name='list'),
    path('add/', views.add_budget_item_view, name='add'),
    path('<int:id>/edit/', views.edit_budget_item_view, name='edit'),
    path('<int:id>/delete/', views.delete_budget_item_view, name='delete'),
    path('analyze/', views.analyze_expenses_view, name='analyze'),
    path('export/csv/', views.export_expenses_csv, name='export_csv'),
]
