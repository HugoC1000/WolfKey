from django.test import TestCase
from django.urls import reverse

from forum.forms import CustomUserCreationForm
from forum.models import User
from forum.services.profile_service import update_profile_info

PAYLOAD = '</script><script>alert(1)</script>'


class NameScriptInjectionTests(TestCase):
    def setUp(self):
        self.attacker = User.objects.create_user(
            school_email='attacker@wpga.ca', password='pass', first_name=PAYLOAD, last_name='X',
        )
        self.attacker.userprofile.allow_schedule_comparison = True
        self.attacker.userprofile.save()
        self.viewer = User.objects.create_user(
            school_email='viewer@wpga.ca', password='pass', first_name='Viewer', last_name='Person',
        )

    def test_profile_page_does_not_break_out_of_script(self):
        self.client.force_login(self.viewer)
        page = self.client.get(reverse('profile', args=[self.attacker.username]))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'id="initial-users-data"')
        self.assertNotContains(page, PAYLOAD)

    def test_search_page_does_not_break_out_of_script(self):
        self.client.force_login(self.attacker)
        page = self.client.get(reverse('search_results_new_page'), {'q': 'Viewer'})
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, PAYLOAD)


class NameValidationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            school_email='named@wpga.ca', password='pass', first_name='Named', last_name='User',
        )

    def test_profile_update_rejects_markup_and_accepts_real_names(self):
        self.assertIn('error', update_profile_info(self.user, self.user, {'first_name': PAYLOAD}))
        self.assertIn('error', update_profile_info(self.user, self.user, {'last_name': 'x' * 51}))
        result = update_profile_info(self.user, self.user, {'first_name': ' José ', 'last_name': "O'Neil-Smith"})
        self.assertNotIn('error', result)
        self.user.refresh_from_db()
        self.assertEqual((self.user.first_name, self.user.last_name), ('José', "O'Neil-Smith"))

    def test_unchanged_legacy_name_does_not_block_profile_edits(self):
        User.objects.filter(id=self.user.id).update(first_name='Model UN & Debate')
        self.user.refresh_from_db()
        result = update_profile_info(self.user, self.user, {'first_name': 'Model UN & Debate', 'bio': 'Hi'})
        self.assertNotIn('error', result)

    def test_signup_rejects_markup_in_names(self):
        form = CustomUserCreationForm({'first_name': PAYLOAD, 'last_name': 'Ok'})
        form.is_valid()
        self.assertIn('first_name', form.errors)
        self.assertNotIn('last_name', form.errors)
