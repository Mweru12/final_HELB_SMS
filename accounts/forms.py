import re
from django import forms
from django.contrib.auth.models import User

class RegistrationForm(forms.ModelForm):
    first_name = forms.CharField(max_length=30, required=True, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'First Name', 'autocomplete': 'off'}))
    last_name = forms.CharField(max_length=30, required=True, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Last Name', 'autocomplete': 'off'}))
    email = forms.EmailField(required=True, widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Email', 'autocomplete': 'off'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Password', 'autocomplete': 'new-password'}))
    confirm_password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Confirm Password', 'autocomplete': 'new-password'}))

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email', 'password']

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("Email already registered.")
        return email

    def clean_first_name(self):
        first_name = self.cleaned_data.get('first_name')
        if first_name and not first_name.replace(' ', '').isalpha():
            raise forms.ValidationError("First name should only contain alphabetic characters or spaces.")
        return first_name

    def clean_last_name(self):
        last_name = self.cleaned_data.get('last_name')
        if last_name and not last_name.replace(' ', '').isalpha():
            raise forms.ValidationError("Last name should only contain alphabetic characters or spaces.")
        return last_name

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get("confirm_password")

        if password != confirm_password:
            raise forms.ValidationError("Passwords do not match.")
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = self.cleaned_data['email'] # Using email as username
        user.set_password(self.cleaned_data['password'])
        if commit:
            user.save()
        return user

from .models import Profile

class UserUpdateForm(forms.ModelForm):
    first_name = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control'}))
    last_name = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control'}))

    class Meta:
        model = User
        fields = ['first_name', 'last_name']

    def clean_first_name(self):
        first_name = self.cleaned_data.get('first_name')
        if first_name and not first_name.replace(' ', '').isalpha():
            raise forms.ValidationError("First name should only contain alphabetic characters or spaces.")
        return first_name

    def clean_last_name(self):
        last_name = self.cleaned_data.get('last_name')
        if last_name and not last_name.replace(' ', '').isalpha():
            raise forms.ValidationError("Last name should only contain alphabetic characters or spaces.")
        return last_name

class ProfileUpdateForm(forms.ModelForm):
    bio = forms.CharField(required=False, widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Tell us something about yourself...'}))
    phone_number = forms.CharField(required=False, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. +254700000000'}))

    class Meta:
        model = Profile
        fields = ['image', 'bio', 'phone_number']
        widgets = {
            'image': forms.FileInput(attrs={'class': 'form-control'}),
        }

    def clean_phone_number(self):
        phone_number = self.cleaned_data.get('phone_number')
        if phone_number:
            phone_number = phone_number.replace(' ', '').replace('-', '')
            # Basic validation for phone number formats (e.g., +254..., 07..., 01...)
            if not re.match(r'^\+?[\d]{10,15}$', phone_number):
                raise forms.ValidationError("Enter a valid phone number (e.g. +254700000000 or 0700000000).")
        return phone_number

class SettingsUpdateForm(forms.ModelForm):
    theme = forms.ChoiceField(choices=[('light', 'Light Mode'), ('dark', 'Dark Mode')], widget=forms.Select(attrs={'class': 'form-select'}))
    overspending_alerts = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}))

    class Meta:
        model = Profile
        fields = ['theme', 'overspending_alerts']
