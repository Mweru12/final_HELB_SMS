from django.contrib import admin
from .models import BudgetPlan, Category, BudgetItem, PrioritizedBudgetItem

# Register your models here.
admin.site.register(BudgetPlan)
admin.site.register(Category)
admin.site.register(BudgetItem)
admin.site.register(PrioritizedBudgetItem)
