from django.shortcuts import render, redirect
from django.contrib.auth import login, logout, authenticate
from django.contrib import messages
import threading
from .models import Profile, AuthTransition
from .forms import RegistrationForm, UserUpdateForm, ProfileUpdateForm, SettingsUpdateForm
from django.contrib.auth.decorators import login_required

from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth.models import User
from django.contrib.auth import views as auth_views

from django.http import JsonResponse

def check_auth_status(request):
    """Polling endpoint: returns JSON status. Does NOT call login() here
    to avoid session-cycling issues inside an AJAX fetch response.
    Instead signals the JS to navigate to /complete-auth/ for the real login."""
    # Already logged in
    if request.user.is_authenticated:
        return JsonResponse({'authenticated': True, 'blocked': False})

    identifier = request.session.get('pending_auth_identifier')
    if identifier:
        try:
            transition = AuthTransition.objects.get(identifier=identifier)
            if not transition.is_expired():
                if transition.status == 'approved':
                    # Signal JS to do a full page navigation to the complete-auth view
                    return JsonResponse({'authenticated': False, 'ready': True, 'blocked': False})
                elif transition.status == 'blocked':
                    # Clean up
                    request.session.pop('pending_auth_identifier', None)
                    request.session.pop('pending_login_uid', None)
                    return JsonResponse({'authenticated': False, 'blocked': True})
            else:
                # Expired — clean up
                request.session.pop('pending_auth_identifier', None)
                request.session.pop('pending_login_uid', None)
        except AuthTransition.DoesNotExist:
            pass

    return JsonResponse({
        'authenticated': False,
        'ready': False,
        'blocked': request.session.get('login_blocked', False)
    })


def complete_auth_view(request):
    """Called by the laptop browser via full page navigation (not AJAX).
    Performs the actual login() so the session cookie is properly set."""
    if request.user.is_authenticated:
        return redirect('dashboard:index')

    identifier = request.session.get('pending_auth_identifier')
    if identifier:
        try:
            transition = AuthTransition.objects.get(identifier=identifier)
            if not transition.is_expired() and transition.status == 'approved':
                login(request, transition.user, backend='django.contrib.auth.backends.ModelBackend')
                request.session.pop('pending_auth_identifier', None)
                request.session.pop('pending_login_uid', None)
                return redirect('dashboard:index')
        except AuthTransition.DoesNotExist:
            pass

    # If something went wrong, back to login
    return redirect('accounts:login')

def send_verification_email(request, user, identifier):
    token = default_token_generator.make_token(user)
    uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
    site_url = request.build_absolute_uri('/')[:-1]
    
    html_message = render_to_string('accounts/email/verify_login.html', {
        'user': user,
        'uidb64': uidb64,
        'token': token,
        'site_url': site_url,
        'identifier': identifier,
    })
    
    def send_email_wrapper():
        try:
            send_mail(
                subject="HELB Smart - Verify your login attempt",
                message=f"Please click the link to verify your login: {site_url}/accounts/verify/{uidb64}/{token}/yes/{identifier}/",
                from_email=None,
                recipient_list=[user.email],
                html_message=html_message,
                fail_silently=False,
            )
            # DEFENSE BACKDOOR: Print the link directly to the laptop terminal
            print(f"\n[DEFENSE BACKDOOR] Verification Link for {user.username}:")
            print(f"{site_url}/accounts/verify/{uidb64}/{token}/yes/{identifier}/ \n")
            
        except Exception as e:
            print(f"Error sending verification email: {e}")

    # Launch email sending in a background thread to make the UI response instant
    threading.Thread(target=send_email_wrapper).start()

def resend_verification_view(request):
    """View to manually trigger an email resend from the modal."""
    uid = request.session.get('pending_login_uid')
    identifier = request.session.get('pending_auth_identifier')
    
    if uid and identifier:
        try:
            user = User.objects.get(pk=uid)
            send_verification_email(request, user, identifier)
            return JsonResponse({'success': True})
        except User.DoesNotExist:
            pass
    return JsonResponse({'success': False, 'error': 'No pending session found.'})
class CustomLoginView(auth_views.LoginView):
    template_name = 'accounts/login.html'
    redirect_authenticated_user = False
    
    def form_valid(self, form):
        user = form.get_user()
        # Create an AuthTransition record for cross-device sync
        transition = AuthTransition.objects.create(user=user)
        self.request.session['pending_auth_identifier'] = str(transition.identifier)
        # Store user ID in session temporarily, but do not login yet
        self.request.session['pending_login_uid'] = user.pk
        # CRITICAL: Force save the session NOW so the identifier is persisted
        # in the DB before the first polling request comes in.
        self.request.session.save()

        send_verification_email(self.request, user, str(transition.identifier))

        # Render the login template with a modal trigger instead of redirecting
        context = self.get_context_data()
        context['show_verify_modal'] = True
        context['verify_email'] = user.email
        return render(self.request, self.template_name, context)

def home_view(request):
    return render(request, 'home.html')

def register_view(request):
    show_verify_modal = False
    verify_email = ""
    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            # Create an AuthTransition record for cross-device sync
            transition = AuthTransition.objects.create(user=user)
            request.session['pending_auth_identifier'] = str(transition.identifier)
            
            send_verification_email(request, user, str(transition.identifier))
            show_verify_modal = True
            verify_email = user.email
            form = RegistrationForm() # Reset form
    else:
        form = RegistrationForm()
        
    return render(request, 'accounts/register.html', {
        'form': form, 
        'show_verify_modal': show_verify_modal,
        'verify_email': verify_email
    })

def login_pending_view(request):
    return render(request, 'accounts/login_pending.html')

def verify_login_view(request, uidb64, token, action, identifier):
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    if user is not None and default_token_generator.check_token(user, token):
        if action == 'yes':
            transition = AuthTransition.objects.filter(identifier=identifier).first()
            if transition:
                transition.status = 'approved'
                transition.save()
            
            # Note: We do NOT call login(request, user) here on the phone
            # because we want the laptop session to be the only one logged in.
            
            # Clear pending session if it exists on the phone
            if 'pending_login_uid' in request.session:
                del request.session['pending_login_uid']
            if 'pending_auth_identifier' in request.session:
                del request.session['pending_auth_identifier']
            return render(request, 'accounts/verify_success.html', {'auto_close': True})
        elif action == 'no':
            transition = AuthTransition.objects.filter(identifier=identifier).first()
            if transition:
                transition.status = 'blocked'
                transition.save()
                
            # Block login attempt
            request.session['login_blocked'] = True
            messages.error(request, "We have blocked that login attempt.")
            return render(request, 'accounts/verify_blocked.html', {'auto_close': True})
    
    messages.error(request, "The verification link is invalid or has expired.")
    return redirect('accounts:login')

@login_required
def prompt_phone_view(request):
    profile = request.user.profile
    if profile.phone_number:
        return redirect('dashboard:index')

    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, request.FILES, instance=profile)
        # We only really care about updating the phone number here
        if form.is_valid():
            form.save()
            messages.success(request, "Phone number saved successfully. You will now receive SMS notifications for budget alerts.")
            # Redirect to the URL they originally wanted to go to, or dashboard
            return redirect('dashboard:index')
    else:
        form = ProfileUpdateForm(instance=profile)

    return render(request, 'accounts/prompt_phone.html', {'form': form})

def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect('accounts:home')

@login_required
def profile_view(request):
    profile, created = Profile.objects.get_or_create(user=request.user)
    mode = request.GET.get('mode', 'view') # Default to view mode
    if request.method == 'POST':
        if 'remove_image' in request.POST:
            if profile.image:
                profile.image.delete(save=False) # Delete physical file if possible
                profile.image = None
                profile.save()
                messages.success(request, "Profile picture removed successfully.")
            return redirect('accounts:profile')

        u_form = UserUpdateForm(request.POST, instance=request.user)
        p_form = ProfileUpdateForm(request.POST, request.FILES, instance=profile)
        if u_form.is_valid() and p_form.is_valid():
            u_form.save()
            p_form.save()
            messages.success(request, "Your profile has been updated!")
            return redirect('accounts:profile') 
        else:
            error_msgs = []
            for field, errors in u_form.errors.items():
                for error in errors:
                    error_msgs.append(f"{field.replace('_', ' ').title()}: {error}")
            for field, errors in p_form.errors.items():
                for error in errors:
                    error_msgs.append(f"{field.replace('_', ' ').title()}: {error}")
            
            if error_msgs:
                messages.error(request, "Update failed: " + " | ".join(error_msgs))
            else:
                messages.error(request, "Update failed due to invalid data.")
            mode = 'edit'
    else:
        u_form = UserUpdateForm(instance=request.user)
        p_form = ProfileUpdateForm(instance=profile)

    context = {
        'u_form': u_form,
        'p_form': p_form,
        'mode': mode
    }
    return render(request, 'accounts/profile.html', context)

@login_required
def settings_view(request):
    profile, created = Profile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        s_form = SettingsUpdateForm(request.POST, instance=profile)
        if s_form.is_valid():
            s_form.save()
            messages.success(request, "Your settings have been updated!")
            return redirect('accounts:settings')
    else:
        s_form = SettingsUpdateForm(instance=profile)

    return render(request, 'accounts/settings.html', {'s_form': s_form})
