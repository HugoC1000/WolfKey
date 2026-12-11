from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.authtoken.models import Token

from forum.models import BitsAward, Post, User
from forum.serializers import FeedUserSerializer, UserSerializer
from forum.services.bits_services import _weekly_standings


class VerifiedBadgeTests(TestCase):
    def setUp(self):
        self.viewer = User.objects.create_user(
            school_email='viewer@wpga.ca', password='password', first_name='View', last_name='Er'
        )
        self.paid_user = User.objects.create_user(
            school_email='paid@wpga.ca', password='password', first_name='Paid', last_name='User',
            is_paid_user=True,
        )
        self.community = User.objects.create_user(
            school_email='club@wpga.ca', password='password', first_name='Chess', last_name='Club',
            is_community_account=True,
        )
        self.client.force_login(self.viewer)

    def test_paid_status_is_exposed_in_public_author_and_profile_payloads(self):
        self.assertTrue(FeedUserSerializer(self.paid_user).data['is_paid_user'])
        self.assertTrue(UserSerializer(self.paid_user).data['is_paid_user'])

    def test_post_card_shows_badge_for_community_and_paid_authors_only(self):
        paid_post = Post.objects.create(title='Paid', content={'blocks': []}, author=self.paid_user)
        community_post = Post.objects.create(title='Community', content={'blocks': []}, author=self.community)
        viewer_post = Post.objects.create(title='Regular', content={'blocks': []}, author=self.viewer)
        anonymous_paid_post = Post.objects.create(
            title='Anonymous paid', content={'blocks': []}, author=self.paid_user, is_anonymous=True
        )

        response = self.client.get(reverse('all_posts'))

        self.assertContains(response, 'alt="Verified account"', count=2)
        self.assertContains(response, paid_post.title)
        self.assertContains(response, community_post.title)
        self.assertContains(response, viewer_post.title)
        self.assertContains(response, anonymous_paid_post.title)

    def test_profile_shows_badge_for_paid_and_community_accounts(self):
        paid_profile = self.client.get(reverse('profile', args=[self.paid_user.username]))
        community_profile = self.client.get(reverse('profile', args=[self.community.username]))
        regular_profile = self.client.get(reverse('profile', args=[self.viewer.username]))

        self.assertContains(paid_profile, 'Verified account')
        self.assertContains(community_profile, 'Verified account')
        self.assertNotContains(regular_profile, 'Verified account')

    def test_search_shows_active_plus_and_weekly_rank_badges(self):
        now = timezone.now()
        active = User.objects.create_user(
            school_email='maple-active@wpga.ca', password='password',
            first_name='Maplebird', last_name='Active',
            wolfkey_plus_expires_at=now + timedelta(days=1),
        )
        expired = User.objects.create_user(
            school_email='maple-expired@wpga.ca', password='password',
            first_name='Maplebird', last_name='Expired',
            wolfkey_plus_expires_at=now - timedelta(days=1),
        )
        BitsAward.objects.create(user=active, reason=BitsAward.Reason.POST, amount=2, key='ranked-search')
        _weekly_standings.cache_clear()
        self.addCleanup(_weekly_standings.cache_clear)

        page = self.client.get(reverse('search_results_new_page'), {'q': 'Maplebird'})
        self.assertContains(page, 'Maplebird Active')
        self.assertContains(page, 'Maplebird Expired')
        self.assertContains(page, 'alt="Verified account"', count=1)
        self.assertContains(page, 'alt="Diamond weekly rank"', count=1)

        token = Token.objects.create(user=self.viewer)
        self.client.logout()
        api = self.client.get(
            reverse('search_users_api'), {'query': 'Maplebird'}, HTTP_AUTHORIZATION=f'Token {token.key}',
        )
        self.assertEqual(api.status_code, 200)
        results = {user['id']: user for user in api.json()['users']}
        self.assertTrue(results[active.id]['is_paid_user'])
        self.assertEqual(results[active.id]['weekly_rank_badge'], 'diamond')
        self.assertFalse(results[expired.id]['is_paid_user'])
        self.assertIsNone(results[expired.id]['weekly_rank_badge'])
