import re
from datetime import date
from dateutil.relativedelta import relativedelta
from django import forms
from .models import BudgetPlan, BudgetItem


class BudgetPlanForm(forms.ModelForm):
    class Meta:
        model = BudgetPlan
        fields = ['total_amount', 'academic_year', 'semester', 'start_date', 'end_date']
        widgets = {
            'total_amount': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Total Loan Amount (KES)'}),
            'academic_year': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 2024/2025'}),
            'semester': forms.Select(attrs={'class': 'form-select'}),
            'start_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'end_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['semester'].empty_label = "Select Semester/Term"
        today = date.today()
        
        # Set 'max' attribute on start_date (no semester starts more than 6 months in the future)
        self.fields['start_date'].widget.attrs['max'] = (today + relativedelta(months=6)).isoformat()
        # end_date: we enforce 3-4 months from start via clean(), but set a reasonable default max
        self.fields['end_date'].widget.attrs['max'] = (today + relativedelta(months=10)).isoformat()
        
        if not kwargs.get('instance'):
            self.fields['academic_year'].initial = f"{today.year}/{today.year + 1}"
            self.fields['semester'].initial = None

    def clean(self):
        cleaned_data = super().clean()
        academic_year = cleaned_data.get('academic_year')
        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')

        if start_date and end_date:
            # ── Semester duration validation: must be 3–4 months ─────────────
            diff = relativedelta(end_date, start_date)
            total_months = diff.years * 12 + diff.months

            if end_date <= start_date:
                self.add_error('end_date', "End date must be after start date.")
            elif total_months < 3:
                self.add_error('end_date', f"Too short ({total_months} month(s)) — semester must be at least 3 months.")
            elif total_months > 4:
                self.add_error('end_date', f"Too long ({total_months} month(s)) — max end date is {(start_date + relativedelta(months=4)).strftime('%d %b %Y')}.")

        if academic_year and start_date and end_date:
            try:
                ay_parts = academic_year.split('/')
                if len(ay_parts) == 2:
                    ay_start, ay_end = map(int, ay_parts)

                    # Ensure dates fall within the academic year years
                    if not (ay_start <= start_date.year <= ay_end):
                        self.add_error('start_date', f"Start date year must be {ay_start} or {ay_end} for academic year {academic_year}.")

                    if not (ay_start <= end_date.year <= ay_end):
                        self.add_error('end_date', f"End date year must be {ay_start} or {ay_end} for academic year {academic_year}.")
            except ValueError:
                pass
        return cleaned_data

    def clean_academic_year(self):
        academic_year = self.cleaned_data.get('academic_year')
        if academic_year:
            if not re.match(r'^\d{4}/\d{4}$', academic_year):
                raise forms.ValidationError("Academic year must be in the format YYYY/YYYY (e.g., 2024/2025).")
            start_year, end_year = academic_year.split('/')
            current_year = date.today().year
            # Strict: Cannot start an academic year more than 1 year in advance
            if int(start_year) > current_year + 1:
                raise forms.ValidationError(f"Academic year is too far in the future.")
            if int(end_year) != int(start_year) + 1:
                raise forms.ValidationError("Academic year range must be consecutive years (e.g., 2024/2025).")
        return academic_year

    def clean_start_date(self):
        start_date = self.cleaned_data.get('start_date')
        # We already do consistency check in clean(), this is for general future-proofing
        return start_date

    def clean_end_date(self):
        end_date = self.cleaned_data.get('end_date')
        return end_date


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = BudgetItem
        fields = ['category', 'description', 'amount', 'date']
        widgets = {
            'category': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Description (Optional - e.g. Lunch at KFC)'
            }),
            'amount': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Amount (KES)'}),
            'date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        self.budget_plan = kwargs.pop('budget_plan', None)
        self.current_expense_id = kwargs.pop('current_expense_id', None)
        super().__init__(*args, **kwargs)
        self.fields['category'].empty_label = "Select Category"
        
        # Autofill today's date and prevent future dates
        today = date.today()
        self.fields['date'].initial = today
        self.fields['date'].widget.attrs['max'] = today.isoformat()

    def clean_date(self):
        item_date = self.cleaned_data.get('date')
        if item_date and item_date.year > date.today().year:
            raise forms.ValidationError(
                f"Date cannot be in a future year. Please enter a date in {date.today().year} or earlier."
            )
        return item_date

    def clean_amount(self):
        amount = self.cleaned_data.get('amount')
        if amount and self.budget_plan:
            from .models import BudgetItem as ExpenseModel
            from django.db.models import Sum
            existing_qs = ExpenseModel.objects.filter(user=self.budget_plan.user)
            if self.current_expense_id:
                existing_qs = existing_qs.exclude(id=self.current_expense_id)
            current_total = existing_qs.aggregate(Sum('amount'))['amount__sum'] or 0
            new_total = current_total + amount
            loan_amount = self.budget_plan.total_amount
            if new_total > loan_amount:
                remaining = loan_amount - current_total
                raise forms.ValidationError(
                    f"This item (KES {amount:,.2f}) would exceed your loan budget. "
                    f"You only have KES {remaining:,.2f} remaining out of KES {loan_amount:,.2f}. "
                    f"Consider reducing the amount or adjusting other budget items."
                )
        return amount
