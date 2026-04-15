import json
from decimal import Decimal
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta
from django.shortcuts import render, redirect
from budget.models import BudgetItem, BudgetPlan, PrioritizedBudgetItem
from accounts.models import Profile
from budget.forms import ExpenseForm
from django.db.models import Sum, Q
from django.db.models.functions import TruncMonth
from django.contrib.auth.decorators import login_required
from budget.utils import get_filtered_expenses

# Dashboard homepage
@login_required
def index(request):
    budget_items = BudgetItem.objects.filter(user=request.user)
    total_expenses = budget_items.aggregate(Sum('amount'))['amount__sum'] or 0
    budget_plan = BudgetPlan.objects.filter(user=request.user).first()
    remaining_budget = budget_plan.total_amount - total_expenses if budget_plan else None

    # Top category
    top_category = None
    top_category_percent = None
    category_totals = []
    if total_expenses > 0:
        category_totals = budget_items.values('category__name').annotate(total=Sum('amount')).order_by('-total')
        if category_totals:
            top_category = category_totals[0]['category__name'] or "Uncategorized"
            top_category_total = category_totals[0]['total']
            top_category_percent = (top_category_total / total_expenses) * 100

    # Simple AI recommendation preview
    if budget_plan and total_expenses > budget_plan.total_amount:
        ai_recommendation = "You have exceeded your budget. Reduce optional budget_items immediately."
    elif budget_plan and total_expenses > Decimal('0.8') * budget_plan.total_amount:
        ai_recommendation = "You’ve used over 80% of your budget. Slow down spending."
    elif budget_plan:
        ai_recommendation = f"You still have {remaining_budget:.2f} left in your budget. Keep tracking budget_items carefully."
    else:
        ai_recommendation = "Set a budget plan to get personalized recommendations."

    # Progress bar percentage
    budget_used_percent = None
    if budget_plan and budget_plan.total_amount > 0:
        budget_used_percent = (total_expenses / budget_plan.total_amount) * 100

    # Overspending Alert (if enabled in profile)
    show_overspending_alert = False
    profile, created = Profile.objects.get_or_create(user=request.user)
    if profile.overspending_alerts and budget_used_percent and budget_used_percent >= 80:
        show_overspending_alert = True

    # Recent budget_items
    recent_expenses = budget_items.order_by('-date')[:5]
    
    add_form = ExpenseForm()

    context = {
        'total_expenses': total_expenses,
        'budget_plan': budget_plan,
        'remaining_budget': remaining_budget,
        'top_category': top_category,
        'ai_recommendation': ai_recommendation,
        'budget_used_percent': budget_used_percent,
        'top_category_percent': top_category_percent,
        'recent_expenses': recent_expenses,
        'show_overspending_alert': show_overspending_alert,
        'add_form': add_form,
    }
    return render(request, 'dashboard/index.html', context)


# Analytics view (Chart.js)
@login_required
def analytics_view(request):
    # ── Filters ──────────────────────────────────────────────────────────────
    time_range  = request.GET.get('time_range', '6')   # months (3/6/12/all)
    cat_filter  = request.GET.get('category', 'all')
    
    today = date.today()
    start_date = None

    # Determine start_date if applicable
    if time_range != 'all':
        try:
            months_back = int(time_range)
            start_date  = today - relativedelta(months=months_back)
        except (ValueError, TypeError):
            pass

    budget_items = get_filtered_expenses(request.user, time_range, cat_filter)

    # All categories for the dropdown
    all_categories = (
        BudgetItem.objects.filter(user=request.user)
        .values_list('category__name', flat=True)
        .distinct()
        .order_by('category__name')
    )
    all_categories = [c for c in all_categories if c]

    total_expenses = budget_items.aggregate(Sum('amount'))['amount__sum'] or 0

    # ── Pie chart: Category breakdown ────────────────────────────────────────
    category_totals = (
        budget_items.values('category__name')
        .annotate(total=Sum('amount'))
        .order_by('-total')
    )
    pie_labels = [cat['category__name'] or 'Uncategorized' for cat in category_totals]
    pie_data   = [float(cat['total']) for cat in category_totals]

    # ── Bar chart: Priority levels ────────────────────────────────────────────
    priority_order = ['Essential', 'Important', 'Optional']
    prioritized_qs = (
        PrioritizedBudgetItem.objects
        .filter(budget_item__user=request.user, budget_item__in=budget_items)
        .values('ai_priority')
        .annotate(total=Sum('budget_item__amount'))
    )
    priority_map = {row['ai_priority']: float(row['total']) for row in prioritized_qs}
    bar_labels = priority_order
    bar_data   = [priority_map.get(p, 0) for p in priority_order]

    # ── Monthly trend (for context in insights) ───────────────────────────────
    monthly_totals = (
        budget_items.annotate(month=TruncMonth('date'))
        .values('month')
        .annotate(total=Sum('amount'))
        .order_by('month')
    )
    monthly_labels = [e['month'].strftime('%b %Y') for e in monthly_totals]
    monthly_data   = [float(e['total']) for e in monthly_totals]

    # ── AI Insights ──────────────────────────────────────────────────────────
    pie_insight = ''
    bar_insight = ''
    total_float = float(total_expenses)

    if total_float > 0:
        # Pie insight – top category + Actionable Advice
        if pie_labels:
            top_cat     = pie_labels[0]
            top_amt     = pie_data[0]
            top_pct     = (top_amt / total_float) * 100
            
            # Actionable advice based on category
            if top_cat in ['Rent', 'Tuition']:
                advice = "Since this is a fixed cost, look for ways to share budget_items or use campus subsidies."
            elif top_cat == 'Food':
                potential_savings = top_amt * 0.15
                advice = f"Consider meal-prepping to cut food costs by 15%, potentially saving you <strong>KES {potential_savings:,.0f}</strong>."
            else:
                advice = f"Reducing spending on {top_cat} by just 10% would free up <strong>KES {top_amt * 0.1:,.0f}</strong> for your emergency fund."

            pie_insight = (
                f"<strong>{top_cat}</strong> takes up <strong>{top_pct:.1f}%</strong> of your budget. "
                f"<br><span class='text-primary fw-bold'>Advice:</span> {advice}"
            )

        # Bar insight – dominant priority + Actionable Advice
        total_prioritized = sum(bar_data)
        if total_prioritized > 0:
            dominant_idx  = bar_data.index(max(bar_data))
            dominant_name = bar_labels[dominant_idx]
            dominant_pct  = (bar_data[dominant_idx] / total_prioritized) * 100
            
            if dominant_name == 'Optional':
                advice = "Your budget is leaking into non-essentials. Limit 'Optional' spending to a fixed KES 500/week to stay afloat."
            elif dominant_name == 'Essential':
                advice = "You are focusing on the right things, but check if any 'Essential' items can be optimized for better value."
            else:
                advice = "Keep a close eye on these 'Important' costs to ensure they don't slide into the 'Essential' category."

            bar_insight   = (
                f"<strong>{dominant_name}</strong> budget_items make up <strong>{dominant_pct:.1f}%</strong> of your total. "
                f"<br><span class='text-primary fw-bold'>Action:</span> {advice}"
            )
        elif pie_labels:
            # Fall back to MoM trend
            if len(monthly_data) >= 2:
                change = ((monthly_data[-1] - monthly_data[-2]) / monthly_data[-2]) * 100
                direction = "increased" if change > 0 else "decreased"
                advice = "Try to maintain this downward trend next month." if change < 0 else "Review last month's transactions to find where you overspent."
                bar_insight = (
                    f"Your spending <strong>{direction} by {abs(change):.1f}%</strong>. "
                    f"<br><span class='text-primary fw-bold'>Advice:</span> {advice}"
                )

    # ── Priority-Category Mapping (for tooltips) ─────────────────────────────
    priority_cats_qs = (
        PrioritizedBudgetItem.objects
        .filter(budget_item__user=request.user, budget_item__in=budget_items)
        .values('ai_priority', 'budget_item__category__name')
        .distinct()
    )
    priority_categories = {p: [] for p in priority_order}
    for item in priority_cats_qs:
        p = item['ai_priority']
        c = item['budget_item__category__name'] or "Uncategorized"
        if p in priority_categories and c not in priority_categories[p]:
            priority_categories[p].append(c)

    # ── Trend Comparison (Period-over-Period) ────────────────────────────────
    comparison_trend = None
    if time_range != 'all':
        try:
            delta = relativedelta(months=int(time_range))
            prev_start = start_date - delta
            prev_end = start_date
            prev_expenses = get_filtered_expenses(request.user, 'all', cat_filter).filter(
                date__gte=prev_start, date__lt=prev_end
            )
            prev_total = prev_expenses.aggregate(Sum('amount'))['amount__sum'] or 0
            
            if prev_total > 0:
                change = ((total_expenses - prev_total) / prev_total) * 100
                comparison_trend = {
                    'percent': abs(float(change)),
                    'direction': 'up' if change > 0 else 'down',
                    'label': f"compared to previous {time_range} months"
                }
        except Exception:
            pass
    else:
        # For 'all', just compare this month vs last month
        this_month_start = today.replace(day=1)
        prev_month_start = this_month_start - relativedelta(months=1)
        
        this_m_total = get_filtered_expenses(request.user, 'all', cat_filter).filter(
            date__gte=this_month_start
        ).aggregate(Sum('amount'))['amount__sum'] or 0
        
        prev_m_total = get_filtered_expenses(request.user, 'all', cat_filter).filter(
            date__gte=prev_month_start, date__lt=this_month_start
        ).aggregate(Sum('amount'))['amount__sum'] or 0
        
        if prev_m_total > 0:
            change = ((this_m_total - prev_m_total) / prev_m_total) * 100
            comparison_trend = {
                'percent': abs(float(change)),
                'direction': 'up' if change > 0 else 'down',
                'label': "compared to last month"
            }

    context = {
        'total_expenses':  total_expenses,
        # Pie
        'pie_labels':      json.dumps(pie_labels),
        'pie_data':        json.dumps(pie_data),
        # Bar
        'bar_labels':      json.dumps(bar_labels),
        'bar_data':        json.dumps(bar_data),
        'priority_categories': json.dumps(priority_categories),
        # Monthly (kept for optional use)
        'monthly_labels':  json.dumps(monthly_labels),
        'monthly_data':    json.dumps(monthly_data),
        # Insights
        'pie_insight':     pie_insight,
        'bar_insight':     bar_insight,
        'comparison_trend': comparison_trend,
        # Filters
        'time_range':      time_range,
        'cat_filter':      cat_filter,
        'all_categories':  all_categories,
        'filter_choices': {'3': 'Last 3M', '6': 'Last 6M'},
    }
    return render(request, 'dashboard/analytics.html', context)



from budget.utils import get_filtered_expenses, get_grouped_expenses

# ── Priority range thresholds (backend AI logic only — not shown to users) ─────
PRIORITY_RANGES = {
    'Essential': 0.40,   # Should not exceed 40% of loan
    'Important': 0.35,   # Should not exceed 35% of loan
    'Optional':  0.25,   # Should not exceed 25% of loan
}

def _get_personalized_suggestions(category_totals, budget_plan, total_expenses):
    """Generate specific, actionable AI recommendations based on spending patterns."""
    suggestions = []
    loan_amount = float(budget_plan.total_amount) if budget_plan else 0

    for cat in category_totals:
        cat_name = cat['category__name'] or 'Uncategorized'
        cat_total = float(cat['total'])
        pct_of_loan = (cat_total / loan_amount * 100) if loan_amount > 0 else 0
        pct_of_total = (cat_total / float(total_expenses) * 100) if total_expenses > 0 else 0

        if cat_name == 'Rent' and pct_of_loan > 30:
            suggestions.append({
                'type': 'warning',
                'icon': 'bi-house-fill',
                'category': 'Rent',
                'message': (
                    f"<strong>Rent</strong> is consuming <strong>{pct_of_loan:.1f}%</strong> of your loan budget. "
                    "Consider splitting the cost with a flatmate or moving to a cheaper shared bedsitter — "
                    "this could cut your rent by <strong>30–40%</strong> and free up funds for other essentials."
                ),
                'action_label': 'Take Action',
                'action_url': 'budget_items:list',
            })
        elif cat_name == 'Food' and pct_of_loan > 20:
            suggestions.append({
                'type': 'warning',
                'icon': 'bi-egg-fried',
                'category': 'Food',
                'message': (
                    f"<strong>Food</strong> is taking up <strong>{pct_of_loan:.1f}%</strong> of your loan. "
                    "Switching from restaurant meals to home-cooked meals (buying rice, beans, eggs, and vegetables weekly) "
                    "can reduce your food costs by up to <strong>50%</strong>. Meal-prepping on Sundays is a great start!"
                ),
                'action_label': 'Take Action',
                'action_url': 'budget_items:list',
            })
        elif cat_name == 'Transport' and pct_of_loan > 15:
            suggestions.append({
                'type': 'info',
                'icon': 'bi-bus-front-fill',
                'category': 'Transport',
                'message': (
                    f"<strong>Transport</strong> is at <strong>{pct_of_loan:.1f}%</strong> of your budget. "
                    "Consider using matatus or cycling for shorter distances. If possible, explore campus shuttle services "
                    "or coordinate with classmates for shared rides — you could save <strong>20–30%</strong> on transport costs."
                ),
                'action_label': 'Take Action',
                'action_url': 'budget_items:list',
            })
        elif cat_name == 'Entertainment' and pct_of_loan > 10:
            suggestions.append({
                'type': 'info',
                'icon': 'bi-controller',
                'category': 'Entertainment',
                'message': (
                    f"<strong>Entertainment</strong> is at <strong>{pct_of_loan:.1f}%</strong> of your loan. "
                    "Consider using free campus facilities — libraries, sports grounds, and student clubs — "
                    "instead of paid alternatives. Cap entertainment spending to keep your budget balanced."
                ),
                'action_label': 'Take Action',
                'action_url': 'budget_items:list',
            })
        elif cat_name == 'Tuition' and pct_of_loan > 35:
            suggestions.append({
                'type': 'info',
                'icon': 'bi-mortarboard-fill',
                'category': 'Tuition',
                'message': (
                    f"<strong>Tuition</strong> is your largest planned allocation at <strong>{pct_of_loan:.1f}%</strong>. "
                    "Check if HELB covers this directly — if so, you may be double-counting. "
                    "Also explore bursary opportunities through your institution's Dean of Students office."
                ),
                'action_label': 'Take Action',
                'action_url': 'budget_items:budget',
            })

    return suggestions


# Recommendations view (dynamic AI-like suggestions)
@login_required
def recommendations_view(request):
    # Handle suggestion dismissal via session
    if request.method == 'POST':
        action = request.POST.get('action')
        suggestion_key = request.POST.get('suggestion_key', '')
        dismissed = request.session.get('dismissed_suggestions', [])
        if action == 'ignore' and suggestion_key not in dismissed:
            dismissed.append(suggestion_key)
            request.session['dismissed_suggestions'] = dismissed
        import json as _json
        return redirect('dashboard:recommendations')

    dismissed_suggestions = request.session.get('dismissed_suggestions', [])

    budget_items = BudgetItem.objects.filter(user=request.user)
    budget_plan = BudgetPlan.objects.filter(user=request.user).first()

    has_emergency_fund = budget_items.filter(category__name='Emergency').exists()
    has_savings = budget_items.filter(category__name='Savings').exists()

    # ── Core budget status suggestions ────────────────────────────────────────
    core_suggestions = []
    if budget_plan:
        total_expenses = budget_items.aggregate(Sum('amount'))['amount__sum'] or 0
        remaining_budget = budget_plan.total_amount - total_expenses
        loan_amount = float(budget_plan.total_amount)

        if total_expenses > budget_plan.total_amount:
            core_suggestions.append({
                'type': 'danger',
                'icon': 'bi-exclamation-octagon-fill',
                'category': 'Budget',
                'message': (
                    "<strong>CRITICAL:</strong> Your planned items have exceeded your loan budget. "
                    "Immediately review and remove or reduce 'Optional' budget items to bring your plan within limits."
                ),
                'action_label': 'Take Action',
                'action_url': 'budget_items:list',
            })
        elif total_expenses > Decimal('0.8') * budget_plan.total_amount:
            core_suggestions.append({
                'type': 'warning',
                'icon': 'bi-exclamation-triangle-fill',
                'category': 'Budget',
                'message': (
                    "<strong>WARNING:</strong> You've allocated over 80% of your loan. "
                    "Limit any remaining 'Optional' items and focus only on essential needs to avoid a deficit."
                ),
                'action_label': 'Take Action',
                'action_url': 'budget_items:budget',
            })
        else:
            if not has_emergency_fund:
                core_suggestions.append({
                    'type': 'success',
                    'icon': 'bi-check-circle-fill',
                    'category': 'Budget',
                    'message': (
                        f"<strong>STABLE:</strong> You have <strong>KES {remaining_budget:,.2f}</strong> unallocated. "
                        f"Consider budgeting <strong>KES {remaining_budget * Decimal('0.1'):,.2f}</strong> for an Emergency fund — "
                        "it acts as a safety net for unexpected costs like medical bills or transport emergencies."
                    ),
                    'action_label': 'Take Action',
                    'action_url': 'budget_items:list',
                })
            else:
                core_suggestions.append({
                    'type': 'success',
                    'icon': 'bi-check-circle-fill',
                    'category': 'Budget',
                    'message': (
                        f"<strong>STABLE:</strong> You have <strong>KES {remaining_budget:,.2f}</strong> unallocated. "
                        "Great job maintaining an Emergency fund! Keep reviewing your plan as the semester progresses."
                    ),
                    'action_label': 'Take Action',
                    'action_url': 'budget_items:list',
                })

        # ── Priority range compliance (AI logic — not shown as ranges to user) ─
        priority_totals = (
            PrioritizedBudgetItem.objects
            .filter(budget_item__user=request.user)
            .values('ai_priority')
            .annotate(total=Sum('budget_item__amount'))
        )
        priority_map = {row['ai_priority']: float(row['total']) for row in priority_totals}

        for priority, max_pct in PRIORITY_RANGES.items():
            tier_total = priority_map.get(priority, 0)
            tier_pct = tier_total / loan_amount if loan_amount > 0 else 0
            if tier_pct > max_pct and priority == 'Optional':
                core_suggestions.append({
                    'type': 'warning',
                    'icon': 'bi-pie-chart-fill',
                    'category': 'Priority Balance',
                    'message': (
                        f"Your <strong>Optional</strong> budget items are taking up a significant portion of your loan. "
                        "These are non-essential items. Review them and consider cutting back to free up funds for more important needs."
                    ),
                    'action_label': 'Take Action',
                    'action_url': 'budget_items:list',
                })

        # ── Category-specific personalized suggestions ─────────────────────────
        category_totals = budget_items.values('category__name').annotate(total=Sum('amount'))
        personalized = _get_personalized_suggestions(category_totals, budget_plan, total_expenses)
        all_suggestions = core_suggestions + personalized
    else:
        all_suggestions = [{
            'type': 'info',
            'icon': 'bi-info-circle-fill',
            'category': 'Setup',
            'message': "No budget plan set. <strong>Set up your HELB Loan budget</strong> to get personalized AI recommendations.",
            'action_label': 'Take Action',
            'action_url': 'budget_items:budget',
        }]

    # Filter out dismissed suggestions
    visible_suggestions = [
        s for s in all_suggestions
        if f"{s['category']}:{s['message'][:30]}" not in dismissed_suggestions
    ]

    # ── Grouped prioritization analysis ───────────────────────────────────────
    prioritized_qs = (
        PrioritizedBudgetItem.objects
        .filter(budget_item__user=request.user)
        .values('budget_item__category__name', 'ai_priority', 'justification')
        .annotate(total_amount=Sum('budget_item__amount'))
        .order_by('ai_priority')
    )

    grouped_prioritized = []
    for item in prioritized_qs:
        grouped_prioritized.append({
            'category_name': item['budget_item__category__name'] or "Uncategorized",
            'amount': item['total_amount'],
            'priority': item['ai_priority'],
            'justification': item['justification']
        })

    context = {
        'suggestions': visible_suggestions,
        'prioritized_expenses': grouped_prioritized,
    }
    return render(request, 'dashboard/recommendations.html', context)
