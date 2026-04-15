from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from .forms import BudgetPlanForm, ExpenseForm
from .models import BudgetPlan, BudgetItem, PrioritizedBudgetItem
from .utils import get_filtered_expenses, check_and_send_alerts
import csv
from django.db.models import Sum
from django.http import HttpResponse, JsonResponse


# ── Private helper ────────────────────────────────────────────────────────────
def _prioritize_single(budget_item, budget_plan=None):
    """Run rule-based AI prioritisation for a single budget_item and persist it."""
    priority = "Optional"
    justification = "This budget_item is considered non-essential."

    category_name = budget_item.category.name if budget_item.category else "Uncategorized"

    # Rule-based priority logic
    if category_name in ['Tuition', 'Rent', 'Food', 'Emergency']:
        priority = "Essential"
        justification = f"{category_name} is a critical living or academic budget_item."
    elif category_name in ['Books', 'Transport']:
        priority = "Important"
        justification = f"{category_name} is necessary for your studies."
    elif budget_item.amount > 5000:
        priority = "Important"
        justification = "High value budget_item, consider if it's necessary."

    # Budget-proportion check
    if budget_plan and budget_plan.total_amount > 0:
        if (budget_item.amount / budget_plan.total_amount) > 0.2:
            justification += " Takes up more than 20% of your total loan."

    PrioritizedBudgetItem.objects.update_or_create(
        budget_item=budget_item,
        defaults={'ai_priority': priority, 'justification': justification},
    )


# ── Budget Plan ───────────────────────────────────────────────────────────────
@login_required
def budget_plan_view(request):
    budget_plan = BudgetPlan.objects.filter(user=request.user).first()
    if request.method == 'POST':
        form = BudgetPlanForm(request.POST, instance=budget_plan)
        if form.is_valid():
            budget = form.save(commit=False)
            budget.user = request.user
            budget.save()
            messages.success(request, "Budget Plan successfully saved.")
            return redirect('dashboard:index')
        else:
            # Collect all errors into a single brief message
            all_errors = []
            for field in form:
                for error in field.errors:
                    all_errors.append(str(error))
            for error in form.non_field_errors():
                all_errors.append(str(error))
            if all_errors:
                messages.error(request, all_errors[0])  # Show the first/most relevant error
    else:
        form = BudgetPlanForm(instance=budget_plan)
    return render(request, 'budget/budget_plan.html', {'form': form})


from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from .utils import get_filtered_expenses, get_grouped_expenses

# ── BudgetItem CRUD ──────────────────────────────────────────────────────────────
@login_required
def budget_item_list_view(request):
    raw_expenses = BudgetItem.objects.filter(user=request.user).order_by('-date')
    all_expenses = get_grouped_expenses(raw_expenses)
    
    page = request.GET.get('page', 1)
    paginator = Paginator(all_expenses, 10)  # Show 10 budget_items per page
    try:
        budget_items = paginator.page(page)
    except PageNotAnInteger:
        budget_items = paginator.page(1)
    except EmptyPage:
        budget_items = paginator.page(paginator.num_pages)
        
    add_form = ExpenseForm()
    return render(request, 'budget/budget_item_list.html', {'budget_items': budget_items, 'add_form': add_form})


@login_required
def add_budget_item_view(request):
    budget_plan = BudgetPlan.objects.filter(user=request.user).first()
    if request.method == 'POST':
        form = ExpenseForm(request.POST, budget_plan=budget_plan)
        if form.is_valid():
            expense_data = form.cleaned_data
            # Consolidate logic: If ANY record for this category exists, merge into it.
            existing = BudgetItem.objects.filter(
                user=request.user,
                category=expense_data['category'],
            ).first()
            
            if existing:
                existing.amount += expense_data['amount']
                # Preserve the original description (don't overwrite it with the new one)
                existing.save()
                budget_item = existing
            else:
                budget_item = form.save(commit=False)
                budget_item.user = request.user
                budget_item.save()
                
            # ── Auto AI analysis ──────────────────────────────────────────
            _prioritize_single(budget_item, budget_plan)
            check_and_send_alerts(request, request.user)
            # ─────────────────────────────────────────────────────────────
            
            messages.success(request, "Budget Item successfully saved.")
            
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'success': True})
            return redirect('budget_items:list')
        else:
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({
                    'success': False,
                    'errors': form.errors,
                    'non_field_errors': [str(e) for e in form.non_field_errors()]
                })
    else:
        form = ExpenseForm(budget_plan=budget_plan)
        
    return render(request, 'budget/add_budget_item.html', {'form': form, 'budget_plan': budget_plan})


@login_required
def edit_budget_item_view(request, id):
    budget_item = get_object_or_404(BudgetItem, id=id, user=request.user)
    budget_plan = BudgetPlan.objects.filter(user=request.user).first()
    
    # Calculate the Total Sum for this category across all entries (to ensure the user edits the TOTAL)
    total_category_sum = BudgetItem.objects.filter(
        user=request.user, 
        category=budget_item.category
    ).aggregate(Sum('amount'))['amount__sum'] or 0

    if request.method == 'POST':
        form = ExpenseForm(request.POST, instance=budget_item, budget_plan=budget_plan, current_expense_id=budget_item.id)
        if form.is_valid():
            # Save the new total into this record
            form.save()
            
            # Consolidate: Delete all OTHER records for this category to avoid double-counting
            BudgetItem.objects.filter(
                user=request.user, 
                category=budget_item.category
            ).exclude(id=budget_item.id).delete()
            
            # ── Auto AI analysis ──────────────────────────────────────────
            _prioritize_single(budget_item, budget_plan)
            check_and_send_alerts(request, request.user)
            # ─────────────────────────────────────────────────────────────
            messages.success(request, f"{budget_item.category.name} total updated and consolidated.")
            return redirect('budget_items:list')
    else:
        # Pre-fill the form with the calculated TOTAL instead of just this record's amount
        form = ExpenseForm(instance=budget_item, budget_plan=budget_plan, current_expense_id=budget_item.id, initial={'amount': total_category_sum})
    
    return render(request, 'budget/edit_budget_item.html', {'form': form, 'budget_item': budget_item})


@login_required
def delete_budget_item_view(request, id):
    budget_item = get_object_or_404(BudgetItem, id=id, user=request.user)
    if request.method == 'POST':
        budget_item.delete()
        messages.success(request, "Budget Item successfully deleted.")
        return redirect('budget_items:list')
    return render(request, 'budget/budget_item_confirm_delete.html', {'budget_item': budget_item})


# ── Bulk AI refresh (manual button kept as secondary action) ──────────────────
def analyze_expenses_view(request):
    budget_items = BudgetItem.objects.filter(user=request.user)
    budget_plan = BudgetPlan.objects.filter(user=request.user).first()
    for budget_item in budget_items:
        _prioritize_single(budget_item, budget_plan)
    return redirect('dashboard:recommendations')


# ── CSV Export ────────────────────────────────────────────────────────────────
@login_required
def export_expenses_csv(request):
    time_range = request.GET.get('time_range', 'all')
    category_name = request.GET.get('category', 'all')
    
    budget_items = get_filtered_expenses(request.user, time_range, category_name)
    
    # Smart filename: expenses_username_Feb2026.csv
    timestamp = timezone.now().strftime("%b%Y")
    filename = f"expenses_{request.user.username}_{timestamp}.csv"
    
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    writer = csv.writer(response)
    writer.writerow(['Date', 'Category', 'Description', 'Amount', 'AI Priority', 'Justification'])

    for budget_item in budget_items:
        category_label = budget_item.category.name if budget_item.category else "General"
        # Get priority info
        priority_info = getattr(budget_item, 'prioritizedbudgetitem', None)
        priority = priority_info.ai_priority if priority_info else "N/A"
        justification = priority_info.justification if priority_info else ""
        
        writer.writerow([
            budget_item.date, 
            category_label, 
            budget_item.description, 
            budget_item.amount,
            priority,
            justification
        ])

    # Append AI insights at the bottom if it's a filtered report
    if time_range != 'all' or category_name != 'all':
        writer.writerow([])
        writer.writerow(['AI SUMMARY & INSIGHTS'])
        
        total = sum(e.amount for e in budget_items)
        writer.writerow([f'Total Spending in this period: KES {total:,.2f}'])
        
        if budget_items.exists():
            top_cat = budget_items.values('category__name').annotate(total=Sum('amount')).order_by('-total').first()
            if top_cat:
                cat_name = top_cat['category__name'] or "Uncategorized"
                cat_total = top_cat['total']
                percent = (cat_total / total * 100) if total > 0 else 0
                writer.writerow([f'Top Category: {cat_name} ({percent:.1f}% of total)'])

    return response
