from django.core.management.base import BaseCommand
from budget.models import Category

class Command(BaseCommand):
    help = 'Populates default budget_item categories'

    def handle(self, *args, **options):
        categories = ['Tuition', 'Rent', 'Food', 'Books', 'Transport', 'Personal', 'Entertainment', 'Emergency']
        for name in categories:
            obj, created = Category.objects.get_or_create(name=name)
            if created:
                self.stdout.write(self.style.SUCCESS(f'Successfully created category "{name}"'))
            else:
                self.stdout.write(f'Category "{name}" already exists')
