from django.db.models import Sum
from datetime import date
from dateutil.relativedelta import relativedelta
from .models import BudgetItem, BudgetPlan
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from decimal import Decimal

def get_filtered_expenses(user, time_range='all', category_name='all'):
    """
    Common filtering logic for analytics and exports.
    """
    budget_items = BudgetItem.objects.filter(user=user)

    # Time filter
    if time_range != 'all':
        try:
            months_back = int(time_range)
            start_date = date.today() - relativedelta(months=months_back)
            budget_items = budget_items.filter(date__gte=start_date)
        except (ValueError, TypeError):
            pass

    # Category filter
    if category_name and category_name != 'all':
        budget_items = budget_items.filter(category__name=category_name)

    return budget_items.order_by('-date')

from django.db.models import Sum, Count

from django.db.models import Sum, Count, Max

def get_grouped_expenses(queryset):
    """
    Groups a queryset of Budget Items by category ONLY, summing the amounts.
    Picking the latest date as the representative date.
    """
    # Group by category only
    category_groups = (
        queryset.values('category__name', 'category__id')
        .annotate(
            total_amount=Sum('amount'), 
            item_count=Count('id'),
            latest_date=Max('date')
        )
        .order_by('-latest_date', 'category__name')
    )
    
    results = []
    for group in category_groups:
        # Get a representative item for the ID (to allow edit/delete of the "latest" or "primary" one)
        # or just pick the latest one added.
        item = queryset.filter(
            category_id=group['category__id'],
            date=group['latest_date']
        ).first()
        
        if item:
            results.append({
                'id': item.id,
                'date': group['latest_date'],
                'category_name': group['category__name'] or "Uncategorized",
                # If counts > 1, maybe hint it's a summary or just show the category name
                'description': item.description,
                'amount': group['total_amount'],
                'is_grouped': group['item_count'] > 1,
                'count': group['item_count']
            })
    return results

def check_and_send_alerts(request, user):
    """
    Checks total budget against plan and sends email if 80% or 100% threshold reached.
    """
    profile = user.profile
    if not profile.overspending_alerts:
        return

    budget_plan = BudgetPlan.objects.filter(user=user).first()
    if not budget_plan or budget_plan.total_amount <= 0:
        return

    total_spent = BudgetItem.objects.filter(user=user).aggregate(Sum('amount'))['amount__sum'] or 0
    percent = (total_spent / budget_plan.total_amount) * 100
    
    threshold = 0
    if percent >= 100:
        threshold = 100
    elif percent >= 80:
        threshold = 80
        
    # Smart Persistence Logic
    # 1. Downward Reset: If spending dropped below 80%, reset memory
    if percent < 80 and profile.last_alert_threshold > 0:
        profile.last_alert_threshold = 0
        profile.save()
        return

    # 2. Trigger Alert: Only if this is a NEW threshold milestone
    if threshold > profile.last_alert_threshold:
        site_url = request.build_absolute_uri('/')[:-1]
        html_message = render_to_string('budget/email/overspending_alert.html', {
            'user': user,
            'percent': percent,
            'threshold': threshold,
            'site_url': site_url
        })
        
        try:
            send_mail(
                subject=f"HELB Smart - Budget Warning: {threshold}% Limit Reached",
                message=f"Alert: You have utilized {percent:.1f}% of your budget.",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                html_message=html_message,
            )
            # Persist to Database: "I have notified them about this level"
            profile.last_alert_threshold = threshold
            profile.save()
        except Exception as e:
            print(f"Error sending budget alert: {e}")
