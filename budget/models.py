from django.db import models
from django.contrib.auth.models import User

# Create your models here.
class BudgetPlan(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, help_text="Total HELB Loan Amount")
    academic_year = models.CharField(max_length=20, help_text="e.g., 2023/2024", blank=True, null=True)
    semester = models.CharField(max_length=20, choices=[
        ('Semester 1', 'Semester 1'),
        ('Semester 2', 'Semester 2'),
        ('Trimester 1', 'Trimester 1'),
        ('Trimester 2', 'Trimester 2'),
        ('Trimester 3', 'Trimester 3'),
    ])
    start_date = models.DateField()
    end_date = models.DateField()

    def __str__(self):
        return f"{self.user.username}'s Budget Plan ({self.academic_year} - {self.semester})"

class Category(models.Model):
    name = models.CharField(max_length=100)

    class Meta: 
        verbose_name_plural = "Categories"

    def __str__(self):
        return self.name

class BudgetItem(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True)
    description = models.CharField(max_length=255, blank=True, null=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    date = models.DateField()

    def __str__(self):
        return f"{self.description} - {self.amount}"

class PrioritizedBudgetItem(models.Model):
    budget_item = models.OneToOneField(BudgetItem, on_delete=models.CASCADE)
    ai_priority = models.CharField(max_length=20, choices=[
        ('Essential', 'Essential'),
        ('Important', 'Important'),
        ('Optional', 'Optional'),
    ])
    justification = models.TextField()

    def __str__(self):
        return f"{self.budget_item.description} ({self.ai_priority})"
