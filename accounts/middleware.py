from django.shortcuts import redirect
from django.urls import reverse

class PhonePromptMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated and not request.user.is_superuser:
            # Paths that don't require phone number Check
            allowed_paths = [
                reverse('accounts:prompt_phone'),
                reverse('accounts:logout'),
                reverse('accounts:login'),
                reverse('accounts:login_pending'),
                reverse('accounts:check_auth'),
                reverse('accounts:complete_auth'),
                # Keep static and media urls accessible
                '/static/',
                '/media/'
            ]

            path_is_allowed = any(request.path.startswith(path) for path in allowed_paths)
            
            if not path_is_allowed:
                try:
                    profile = request.user.profile
                    if not profile.phone_number:
                        return redirect('accounts:prompt_phone')
                except Exception:
                    pass

        response = self.get_response(request)
        return response
