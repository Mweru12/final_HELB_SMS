from django.test import TestCase
from accounts.forms import RegistrationForm, ProfileUpdateForm

class ValidationTestCase(TestCase):
    def test_registration_name_validation(self):
        # Valid names
        form = RegistrationForm(data={
            'first_name': 'John',
            'last_name': 'Doe',
            'email': 'john@example.com',
            'password': 'password123',
            'confirm_password': 'password123'
        })
        self.assertTrue(form.is_valid(), form.errors)

        # Invalid numeric first name
        form = RegistrationForm(data={
            'first_name': 'John123',
            'last_name': 'Doe',
            'email': 'john2@example.com',
            'password': 'password123',
            'confirm_password': 'password123'
        })
        self.assertFalse(form.is_valid())
        self.assertIn('first_name', form.errors)
        self.assertEqual(form.errors['first_name'][0], "First name should only contain alphabetic characters.")

        # Invalid numeric last name
        form = RegistrationForm(data={
            'first_name': 'John',
            'last_name': 'Doe99',
            'email': 'john3@example.com',
            'password': 'password123',
            'confirm_password': 'password123'
        })
        self.assertFalse(form.is_valid())
        self.assertIn('last_name', form.errors)

    def test_profile_phone_validation(self):
        # Valid phone
        form = ProfileUpdateForm(data={'phone_number': '+254700000000'})
        self.assertTrue(form.is_valid(), form.errors)

        form = ProfileUpdateForm(data={'phone_number': '0700000000'})
        self.assertTrue(form.is_valid(), form.errors)

        # Invalid phone
        form = ProfileUpdateForm(data={'phone_number': 'not-a-number'})
        self.assertFalse(form.is_valid())
        self.assertIn('phone_number', form.errors)
