from django.test import TestCase
from budget.forms import BudgetPlanForm

class ExpenseValidationTestCase(TestCase):
    def test_academic_year_validation(self):
        # Valid format
        form = BudgetPlanForm(data={
            'total_amount': 50000,
            'academic_year': '2024/2025',
            'semester': 'Semester 1',
            'start_date': '2024-09-01',
            'end_date': '2024-12-31'
        })
        self.assertTrue(form.is_valid(), form.errors)

        # Invalid format
        form = BudgetPlanForm(data={
            'total_amount': 50000,
            'academic_year': '2024-2025', # Hyphen instead of slash
            'semester': 'Semester 1',
            'start_date': '2024-09-01',
            'end_date': '2024-12-31'
        })
        self.assertFalse(form.is_valid())
        self.assertIn('academic_year', form.errors)

        # Non-consecutive years
        form = BudgetPlanForm(data={
            'total_amount': 50000,
            'academic_year': '2024/2026',
            'semester': 'Semester 1',
            'start_date': '2024-09-01',
            'end_date': '2024-12-31'
        })
        self.assertFalse(form.is_valid())
        self.assertIn('academic_year', form.errors)
        self.assertEqual(form.errors['academic_year'][0], "Academic year range must be consecutive years (e.g., 2024/2025).")
