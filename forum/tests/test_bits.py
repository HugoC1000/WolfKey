from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from forum.models import BitsAward, Comment, NameColorUnlock, Post, Solution, User
from forum.services import bits_services
from forum.services.comment_services import create_comment_service, delete_comment_service
from forum.services.post_services import (
    create_post_service, delete_post_service, get_post_detail_service, like_post_service, unlike_post_service,
)
from forum.services.solution_services import accept_solution_service, create_solution_service, delete_solution_service, vote_solution_service

CONTENT = {'blocks': [{'type': 'paragraph', 'data': {'text': 'Helpful text'}}]}
POST_DATA = {'title': 'Q', 'content': CONTENT, 'is_anonymous': False}


def make_user(name):
    return User.objects.create_user(
        password='bitspass',
        school_email=f'{name}@wpga.ca',
        first_name=name.capitalize(),
        last_name='Tester',
    )


def bits(user):
    user.userprofile.refresh_from_db()
    return user.userprofile.points


class BitsEarningTests(TestCase):
    def setUp(self):
        self.author = make_user('author')
        self.helper = make_user('helper')
        self.post = Post.objects.get(id=create_post_service(self.author, POST_DATA)['id'])

    def solve(self, user=None):
        result = create_solution_service(user or self.helper, self.post.id, {'content': CONTENT})
        return Solution.objects.get(id=result['id'])

    def comment(self, user, solution):
        result = create_comment_service(user, solution.id, {'content': CONTENT})
        return Comment.objects.get(id=result['id'])

    def test_contributions_award_their_authors(self):
        self.assertEqual(bits(self.author), 1)
        solution = self.solve()
        self.assertEqual(bits(self.helper), 0)
        self.assertEqual(bits(self.author), 1)
        self.comment(self.author, solution)
        self.assertEqual(bits(self.author), 2)

    def test_invalid_content_earns_nothing(self):
        result = create_solution_service(self.helper, self.post.id, {'content': {'blocks': []}})
        self.assertIn('error', result)
        self.assertEqual(bits(self.helper), 0)

    def test_upvotes_count_once_per_user_and_exclude_author(self):
        like_post_service(self.author, self.post.id)
        self.assertEqual(bits(self.author), 1)
        like_post_service(self.helper, self.post.id)
        unlike_post_service(self.helper, self.post.id)
        like_post_service(self.helper, self.post.id)
        self.assertEqual(bits(self.author), 2)

    def test_upvote_bonus_is_capped(self):
        for index in range(5):
            like_post_service(make_user(f'voter{index}'), self.post.id)
        self.assertEqual(bits(self.author), 4)

    def test_replies_do_not_award_the_post_author(self):
        solution = self.solve()
        self.comment(self.helper, solution)
        self.comment(self.helper, solution)
        self.assertEqual(bits(self.author), 1)
        self.assertEqual(bits(self.helper), 2)

    def test_view_bonus_needs_unique_signed_in_readers(self):
        get_post_detail_service(self.author, self.post.id)
        readers = [make_user(f'reader{index}') for index in range(25)]
        for reader in readers[:9]:
            get_post_detail_service(reader, self.post.id)
            get_post_detail_service(reader, self.post.id)
        self.assertEqual(bits(self.author), 1)
        get_post_detail_service(readers[9], self.post.id)
        self.assertEqual(bits(self.author), 2)
        for reader in readers[10:]:
            get_post_detail_service(reader, self.post.id)
        self.assertEqual(bits(self.author), 3)

    def test_accepted_solution_bonus_follows_current_acceptance(self):
        solution = self.solve()
        accept_solution_service(self.author, solution.id)
        self.assertEqual(bits(self.helper), 1)
        accept_solution_service(self.author, solution.id)
        self.assertEqual(bits(self.helper), 0)
        accept_solution_service(self.author, solution.id)
        self.assertEqual(bits(self.helper), 1)

    def test_accepting_own_solution_earns_no_bonus(self):
        solution = self.solve(self.author)
        accept_solution_service(self.author, solution.id)
        self.assertEqual(bits(self.author), 1)

    def test_solution_vote_score_caps_and_changes_with_votes(self):
        solution = self.solve()
        voters = [make_user(f'solutionvoter{i}') for i in range(5)]
        vote_solution_service(self.helper, solution.id, 'upvote')
        self.assertEqual(bits(self.helper), 0)
        for voter in voters:
            vote_solution_service(voter, solution.id, 'upvote')
        self.assertEqual(bits(self.helper), 3)
        for voter in voters:
            vote_solution_service(voter, solution.id, 'downvote')
            vote_solution_service(voter, solution.id, 'downvote')
        self.assertEqual(bits(self.helper), -3)
        vote_solution_service(voters[0], solution.id, 'upvote')
        vote_solution_service(voters[0], solution.id, 'upvote')
        vote_solution_service(voters[1], solution.id, 'upvote')
        vote_solution_service(voters[1], solution.id, 'upvote')
        self.assertEqual(bits(self.helper), -1)
        delete_solution_service(self.helper, solution.id)
        self.assertEqual(bits(self.helper), 0)

    def test_solution_vote_adjustments_exclude_existing_votes(self):
        from forum.models import SolutionUpvote
        solution = self.solve()
        SolutionUpvote.objects.create(solution=solution, user=self.author)
        vote_solution_service(make_user('newvoter'), solution.id, 'upvote')
        self.assertEqual(bits(self.helper), 1)
        vote_solution_service(self.author, solution.id, 'downvote')
        self.assertEqual(bits(self.helper), 1)
        vote_solution_service(self.author, solution.id, 'downvote')
        self.assertEqual(bits(self.helper), 0)

    def test_inactive_users_do_not_earn(self):
        self.author.is_active = False
        self.author.save()
        like_post_service(make_user('voter'), self.post.id)
        self.assertEqual(bits(self.author), 1)


class BitsReversalTests(TestCase):
    def setUp(self):
        self.author = make_user('author')
        self.helper = make_user('helper')
        self.post = Post.objects.get(id=create_post_service(self.author, POST_DATA)['id'])
        self.solution = Solution.objects.get(
            id=create_solution_service(self.helper, self.post.id, {'content': CONTENT})['id']
        )

    def test_deleting_a_solution_reverses_its_awards(self):
        create_comment_service(self.author, self.solution.id, {'content': CONTENT})
        delete_solution_service(self.helper, self.solution.id)
        self.assertEqual(bits(self.helper), 0)
        self.assertEqual(bits(self.author), 1)

    def test_deleting_a_comment_reverses_its_awards(self):
        comment_id = create_comment_service(self.helper, self.solution.id, {'content': CONTENT})['id']
        delete_comment_service(self.helper, comment_id)
        self.assertEqual(bits(self.helper), 0)

    def test_old_reply_award_is_preserved_and_reversed_on_deletion(self):
        BitsAward.objects.create(user=self.author, reason=BitsAward.Reason.POST_REPLY, amount=1,
                                 key='legacy_reply', post=self.post, solution=self.solution)
        self.author.userprofile.refresh_from_db()
        self.author.userprofile.points += 1
        self.author.userprofile.save()
        delete_solution_service(self.helper, self.solution.id)
        self.assertEqual(bits(self.author), 1)

    def test_deleting_a_post_reverses_every_award_it_produced(self):
        like_post_service(make_user('voter'), self.post.id)
        delete_post_service(self.author, self.post.id)
        self.assertEqual(bits(self.author), 0)
        self.assertEqual(bits(self.helper), 0)
        self.assertFalse(BitsAward.objects.filter(reversed_at__isnull=True).exists())

    def test_moderator_delete_reverses_awards(self):
        Post.objects.filter(id=self.post.id).delete()
        self.assertEqual(bits(self.author), 0)

    def test_reversal_can_leave_a_negative_balance(self):
        self.author.userprofile.points = 0
        self.author.userprofile.save()
        delete_post_service(self.author, self.post.id)
        self.assertEqual(bits(self.author), -1)


class NameColorShopTests(TestCase):
    def setUp(self):
        self.user = make_user('shopper')
        self.user.userprofile.points = 85
        self.user.userprofile.save()

    def test_purchase_spends_bits_and_equips(self):
        result = bits_services.purchase_name_color_service(self.user, 'gold')
        self.assertEqual(result['balance'], 5)
        self.assertEqual(bits(self.user), 5)
        self.assertEqual(self.user.userprofile.name_color, 'gold')
        self.assertEqual(bits_services.name_color_hex(self.user.userprofile), '#CA8A04')

    def test_purchase_rejects_unknown_owned_and_unaffordable_colors(self):
        self.assertEqual(bits_services.purchase_name_color_service(self.user, '#ff0000')['status'], 404)
        bits_services.purchase_name_color_service(self.user, 'gold')
        self.assertEqual(bits_services.purchase_name_color_service(self.user, 'gold')['status'], 409)
        self.assertEqual(bits_services.purchase_name_color_service(self.user, 'emerald')['status'], 400)
        self.assertEqual(bits(self.user), 5)

    def test_equip_requires_ownership_and_allows_default(self):
        self.assertEqual(bits_services.equip_name_color_service(self.user, 'ocean')['status'], 403)
        bits_services.purchase_name_color_service(self.user, 'ocean')
        bits_services.purchase_name_color_service(self.user, 'crimson')
        bits_services.equip_name_color_service(self.user, 'ocean')
        self.user.userprofile.refresh_from_db()
        self.assertEqual(self.user.userprofile.name_color, 'ocean')
        bits_services.equip_name_color_service(self.user, '')
        self.user.userprofile.refresh_from_db()
        self.assertIsNone(bits_services.name_color_hex(self.user.userprofile))
        self.assertEqual(NameColorUnlock.objects.filter(user=self.user).count(), 2)

    def test_shop_lists_balance_and_flags(self):
        bits_services.purchase_name_color_service(self.user, 'crimson')
        shop = bits_services.get_name_color_shop(self.user)
        self.assertEqual(shop['balance'], 60)
        crimson = next(color for color in shop['colors'] if color['key'] == 'crimson')
        gold = next(color for color in shop['colors'] if color['key'] == 'gold')
        self.assertTrue(crimson['owned'] and crimson['active'])
        self.assertFalse(gold['affordable'])

    def test_plus_costs_60_bits_for_30_days(self):
        self.user.userprofile.points = 59
        self.user.userprofile.save()
        self.assertEqual(bits_services.get_bits_shop(self.user)['wolfkey_plus']['price'], 60)
        self.assertEqual(bits_services.purchase_wolfkey_plus_service(self.user)['status'], 400)
        self.user.userprofile.points = 60
        self.user.userprofile.save()
        result = bits_services.purchase_wolfkey_plus_service(self.user)
        self.assertEqual(result['balance'], 0)
        self.assertEqual(result['wolfkey_plus']['days'], 30)
        self.assertTrue(result['wolfkey_plus']['active'])


class BitsLeaderboardTests(TestCase):
    def test_empty_leaderboard(self):
        make_user('nobody')
        self.assertEqual(bits_services.get_bits_leaderboard(), [])

    def test_ranks_active_users_by_balance(self):
        users = [make_user(f'ranked{index}') for index in range(3)]
        for user, points in zip(users, (5, 12, 8)):
            user.userprofile.points = points
            user.userprofile.save()
        users[1].is_active = False
        users[1].save()
        board = bits_services.get_bits_leaderboard()
        self.assertEqual([(row['rank'], row['user'], row['bits']) for row in board], [(1, users[2], 8), (2, users[0], 5)])

    def test_bits_and_home_handle_leaders_without_a_picture(self):
        leader = make_user('pictureless')
        leader.userprofile.points = 5
        leader.userprofile.profile_picture = None
        leader.userprofile.save()
        self.client.force_login(make_user('viewer'))
        self.assertEqual(self.client.get(reverse('bits')).status_code, 200)
        home = self.client.get(reverse('for_you'))
        self.assertContains(home, 'Unranked')
        self.assertContains(home, f'home-bits-avatar" src="{settings.MEDIA_URL}profile_pictures/default.png"')


class BitsEndpointTests(TestCase):
    def setUp(self):
        self.user = make_user('buyer')
        self.user.userprofile.points = 27
        self.user.userprofile.save()

    def test_bits_page_buys_and_equips_colors(self):
        self.client.force_login(self.user)
        page = self.client.get(reverse('bits'))
        self.assertContains(page, 'Crimson')
        self.assertContains(page, 'diamondRank-small.png')
        self.assertContains(page, 'All other earners')
        self.client.post(reverse('purchase_name_color', args=['crimson']))
        self.assertEqual(bits(self.user), 2)
        self.client.post(reverse('equip_name_color'), {'color': ''})
        self.user.userprofile.refresh_from_db()
        self.assertEqual(self.user.userprofile.name_color, '')
        self.assertEqual(self.client.get(reverse('purchase_name_color', args=['gold'])).status_code, 405)

    def test_profile_shows_equipped_color(self):
        bits_services.purchase_name_color_service(self.user, 'crimson')
        self.client.force_login(self.user)
        page = self.client.get(reverse('profile', args=[self.user.username]))
        self.assertContains(page, 'style="color: #DC2626;"')

    def test_api_shop_purchase_and_leaderboard(self):
        client = APIClient()
        client.force_authenticate(self.user)
        shop = client.get(reverse('api_bits_shop')).json()
        self.assertEqual(shop['balance'], 27)
        self.assertTrue(shop['earning_rules'])
        self.assertEqual(client.post(reverse('api_purchase_name_color', args=['gold'])).status_code, 400)
        result = client.post(reverse('api_purchase_name_color', args=['crimson'])).json()
        self.assertEqual(result['balance'], 2)
        self.assertEqual(client.post(reverse('api_equip_name_color'), {'color': 'gold'}, format='json').status_code, 403)
        leaderboard = client.get(reverse('api_bits_leaderboard')).json()
        self.assertEqual(leaderboard['current_rank'], 1)
        board = leaderboard['leaderboard']
        self.assertEqual(board[0]['user']['username'], self.user.username)
        self.assertEqual(board[0]['name_color'], '#DC2626')
        profile = client.get(reverse('api_get_current_profile')).json()
        self.assertEqual(profile['userprofile']['name_color'], '#DC2626')

    def test_leaderboard_does_not_rank_nonpositive_balances(self):
        client = APIClient()
        client.force_authenticate(self.user)
        for balance in (0, -1):
            with self.subTest(balance=balance):
                self.user.userprofile.points = balance
                self.user.userprofile.save(update_fields=['points'])
                leaderboard = client.get(reverse('api_bits_leaderboard')).json()
                self.assertEqual(leaderboard['current_bits'], balance)
                self.assertIsNone(leaderboard['current_rank'])
                self.assertEqual(leaderboard['leaderboard'], [])

    def test_leaderboard_api_query_count_does_not_grow_with_rows(self):
        client = APIClient()
        client.force_authenticate(self.user)
        url = reverse('api_bits_leaderboard')
        bits_services._grant(self.user, BitsAward.Reason.POST, 'leaderboard:buyer')
        bits(self.user)
        self.addCleanup(bits_services._weekly_standings.cache_clear)

        bits_services._weekly_standings.cache_clear()
        with self.assertNumQueries(4):
            single = client.get(url).json()
        self.assertEqual(len(single['weekly_leaderboard']), 1)

        for index in range(5):
            user = make_user(f'leader{index}')
            bits_services._grant(user, BitsAward.Reason.POST, f'leaderboard:{index}')
        bits_services._weekly_standings.cache_clear()
        with self.assertNumQueries(4):
            multiple = client.get(url).json()
        self.assertEqual(len(multiple['weekly_leaderboard']), 6)
