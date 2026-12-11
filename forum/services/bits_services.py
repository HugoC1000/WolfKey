from datetime import datetime, time, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.db.models import F, Q, Sum
from django.utils import timezone

from forum.models import BitsAward, NameColorUnlock, Post, PostView, User, UserProfile
from uuid import uuid4
from forum.services.results import service_error

Reason = BitsAward.Reason

BITS_FOR = {
    Reason.POST: 1,
    Reason.COMMENT: 1,
    Reason.POST_UPVOTE: 1,
    Reason.POST_VIEWS: 1,
    Reason.ACCEPTED_SOLUTION: 1,
}

SOLUTION_VOTES = 'solution_votes'
SOLUTION_VOTE_STATE = 'solution_vote_state'

POST_BONUS_CAPS = {
    Reason.POST_UPVOTE: 3,
    Reason.POST_VIEWS: 2,
}

READERS_PER_VIEW_BONUS = 10

NAME_COLORS = {
    'crimson': ('Crimson', '#DC2626', 25),
    'tangerine': ('Tangerine', '#EA580C', 25),
    'emerald': ('Emerald', '#059669', 45),
    'ocean': ('Ocean', '#0284C7', 45),
    'violet': ('Violet', '#7C3AED', 60),
    'rose': ('Rose', '#DB2777', 60),
    'gold': ('Gold', '#CA8A04', 80),
}

LEADERBOARD_SIZE = 20
WEEKLY_BADGE_TIERS = ((5, 'diamond'), (20, 'gold'), (50, 'silver'))
WEEKLY_BADGE_FALLBACK = 'bronze'
WEEKLY_RANK_TIMEZONE = ZoneInfo('America/Vancouver')
WOLFKEY_PLUS_PRICE = 60
WOLFKEY_PLUS_DAYS = 30


def _grant(user, reason, key, *, post=None, solution=None, comment=None):
    if user is None or not user.is_active:
        return
    links = {'post': post, 'solution': solution, 'comment': comment}
    with transaction.atomic():
        try:
            with transaction.atomic():
                award, created = BitsAward.objects.select_for_update().get_or_create(
                    key=key,
                    defaults={'user': user, 'reason': reason, 'amount': BITS_FOR[reason], **links},
                )
        except IntegrityError:
            return
        if not created:
            if award.reversed_at is None:
                return
            award.reversed_at = None
            for field, value in links.items():
                setattr(award, field, value)
            award.save(update_fields=['reversed_at', *links])
        UserProfile.objects.filter(user_id=award.user_id).update(points=F('points') + award.amount)


def _grant_post_bonus(post, reason, key, **links):
    with transaction.atomic():
        Post.objects.select_for_update().only('id').get(id=post.id)
        earned = BitsAward.objects.filter(post=post, reason=reason, reversed_at__isnull=True).count()
        if earned < POST_BONUS_CAPS[reason]:
            _grant(post.author, reason, key, post=post, **links)


def reverse_awards_for(**content):
    with transaction.atomic():
        awards = list(BitsAward.objects.select_for_update().filter(reversed_at__isnull=True, **content))
        for award in awards:
            if award.reason != SOLUTION_VOTE_STATE:
                UserProfile.objects.filter(user_id=award.user_id).update(points=F('points') - award.amount)
        BitsAward.objects.filter(id__in=[award.id for award in awards]).update(reversed_at=timezone.now())


def _is_other_user(user, post):
    return user is not None and user.is_authenticated and post.author_id not in (None, user.id)


def award_post_created(post):
    _grant(post.author, Reason.POST, f'post:{post.id}', post=post)


def award_comment_created(comment):
    solution = comment.solution
    post = solution.post
    _grant(comment.author, Reason.COMMENT, f'comment:{comment.id}', post=post, solution=solution, comment=comment)


def award_post_upvote(post, voter):
    if _is_other_user(voter, post):
        _grant_post_bonus(post, Reason.POST_UPVOTE, f'post_upvote:{post.id}:{voter.id}')


def update_solution_vote_award(solution, voter, vote_type):
    """Count votes cast after rollout; the caller locks the solution."""
    if not solution.author.is_active:
        return
    if voter.id == solution.author_id:
        return
    key = f'solution_vote_state:{solution.id}:{voter.id}'
    if vote_type is None:
        BitsAward.objects.filter(key=key, reason=SOLUTION_VOTE_STATE).delete()
    else:
        BitsAward.objects.update_or_create(
            key=key,
            defaults={
                'user': solution.author, 'reason': SOLUTION_VOTE_STATE,
                'amount': 1 if vote_type == 'upvote' else -1,
                'post': solution.post, 'solution': solution,
            },
        )
    score = BitsAward.objects.filter(solution=solution, reason=SOLUTION_VOTE_STATE, reversed_at__isnull=True).aggregate(total=Sum('amount'))['total'] or 0
    target = max(-3, min(3, score))
    current = BitsAward.objects.filter(
        solution=solution, reason=SOLUTION_VOTES, reversed_at__isnull=True,
    ).aggregate(total=Sum('amount'))['total'] or 0
    delta = target - current
    if delta:
        BitsAward.objects.create(
            user=solution.author, reason=SOLUTION_VOTES, amount=delta,
            key=f'solution_votes:{solution.id}:{uuid4().hex}', post=solution.post, solution=solution,
        )
        UserProfile.objects.filter(user_id=solution.author_id).update(points=F('points') + delta)


def record_post_view(post, viewer):
    if not _is_other_user(viewer, post):
        return
    cap = POST_BONUS_CAPS[Reason.POST_VIEWS]
    earned = BitsAward.objects.filter(post=post, reason=Reason.POST_VIEWS).count()
    if earned >= cap:
        return
    _, created = PostView.objects.get_or_create(post=post, user=viewer)
    if not created:
        return
    readers = PostView.objects.filter(post=post).count()
    for milestone in range(earned + 1, min(readers // READERS_PER_VIEW_BONUS, cap) + 1):
        _grant_post_bonus(post, Reason.POST_VIEWS, f'post_views:{post.id}:{milestone}')


def update_accepted_solution_award(post, previous_solution, new_solution):
    if previous_solution is not None:
        reverse_awards_for(solution=previous_solution, reason=Reason.ACCEPTED_SOLUTION)
    if new_solution is not None and new_solution.author_id != post.author_id:
        _grant(
            new_solution.author, Reason.ACCEPTED_SOLUTION, f'accepted_solution:{new_solution.id}',
            post=post, solution=new_solution,
        )


def name_color_hex(profile):
    color = NAME_COLORS.get(profile.name_color)
    return color[1] if color else None


def get_name_color_shop(user):
    profile = UserProfile.objects.get(user=user)
    owned = set(NameColorUnlock.objects.filter(user=user).values_list('color', flat=True))
    return {
        'balance': profile.points,
        'active_color': profile.name_color or None,
        'colors': [
            {
                'key': key,
                'label': label,
                'hex': hex_value,
                'price': price,
                'owned': key in owned,
                'active': key == profile.name_color,
                'affordable': key in owned or profile.points >= price,
            }
            for key, (label, hex_value, price) in NAME_COLORS.items()
        ],
    }


def _wolfkey_plus_offer(user, balance):
    active = user.has_wolfkey_plus
    return {
        'price': WOLFKEY_PLUS_PRICE,
        'days': WOLFKEY_PLUS_DAYS,
        'active': active,
        'expires_at': user.wolfkey_plus_expires_at if active and not user.is_paid_user else None,
        'affordable': balance >= WOLFKEY_PLUS_PRICE,
    }


def get_bits_shop(user):
    shop = get_name_color_shop(user)
    shop['wolfkey_plus'] = _wolfkey_plus_offer(user, shop['balance'])
    return shop


@transaction.atomic
def purchase_wolfkey_plus_service(user):
    profile = UserProfile.objects.select_for_update().select_related('user').get(user_id=user.pk)
    account = profile.user
    if not account.is_active:
        return service_error('This account is inactive.', 403)
    if account.has_wolfkey_plus:
        return service_error('WolfKey Plus is already active on your account.', 409)
    if profile.points < WOLFKEY_PLUS_PRICE:
        return service_error(f'WolfKey Plus costs {WOLFKEY_PLUS_PRICE} Bits. You have {profile.points}.')

    account.wolfkey_plus_expires_at = timezone.now() + timedelta(days=WOLFKEY_PLUS_DAYS)
    User.objects.filter(pk=account.pk).update(
        wolfkey_plus_expires_at=account.wolfkey_plus_expires_at,
    )
    profile.points -= WOLFKEY_PLUS_PRICE
    profile.save(update_fields=['points', 'updated_at'])
    return {
        'balance': profile.points,
        'wolfkey_plus': _wolfkey_plus_offer(account, profile.points),
        'message': f'WolfKey Plus is active for {WOLFKEY_PLUS_DAYS} days.',
    }


def purchase_name_color_service(user, color_key):
    color = NAME_COLORS.get(color_key)
    if color is None:
        return service_error('Unknown name color', 404)
    label, _, price = color
    if not user.is_active:
        return service_error('This account is inactive.', 403)
    with transaction.atomic():
        profile = UserProfile.objects.select_for_update().get(user=user)
        if NameColorUnlock.objects.filter(user=user, color=color_key).exists():
            return service_error(f'You already own {label}.', 409)
        if profile.points < price:
            return service_error(f'{label} costs {price} bits. You have {profile.points}.')
        NameColorUnlock.objects.create(user=user, color=color_key, price_paid=price)
        profile.points -= price
        profile.name_color = color_key
        profile.save(update_fields=['points', 'name_color', 'updated_at'])
    return {'balance': profile.points, 'active_color': color_key, 'message': f'{label} unlocked'}


def equip_name_color_service(user, color_key):
    color_key = color_key or ''
    if color_key and color_key not in NAME_COLORS:
        return service_error('Unknown name color', 404)
    if color_key and not NameColorUnlock.objects.filter(user=user, color=color_key).exists():
        return service_error('Buy this color before equipping it.', 403)
    UserProfile.objects.filter(user=user).update(name_color=color_key, updated_at=timezone.now())
    return {'active_color': color_key or None, 'message': 'Name color updated'}


def get_earning_rules():
    rules = [
        {
            'reason': reason.value,
            'label': reason.label,
            'bits': BITS_FOR[reason],
            'cap_per_post': POST_BONUS_CAPS.get(reason),
        }
        for reason in BITS_FOR
    ]
    rules.append({
        'reason': SOLUTION_VOTES,
        'label': 'Solution votes (+1 per upvote, -1 per downvote; -3 to +3 per solution)',
        'bits': 1,
        'cap_per_post': None,
    })
    return rules


def _week_start(now):
    local_date = now.astimezone(WEEKLY_RANK_TIMEZONE).date()
    return local_date - timedelta(days=local_date.weekday())


def get_weekly_rank_guide():
    guide = []
    first_rank = 1
    for cutoff, tier in WEEKLY_BADGE_TIERS:
        ranks = f'Top {cutoff}' if first_rank == 1 else f'{first_rank}–{cutoff}'
        guide.append({'tier': tier, 'ranks': ranks})
        first_rank = cutoff + 1
    guide.append({'tier': WEEKLY_BADGE_FALLBACK, 'ranks': 'All other earners'})
    return guide


def _weekly_scores(monday):
    start = datetime.combine(monday, time.min, tzinfo=WEEKLY_RANK_TIMEZONE)
    end = start + timedelta(days=7)
    return (
        BitsAward.objects.filter(
            created_at__gte=start, created_at__lt=end,
            reversed_at__isnull=True, user__is_active=True,
        ).exclude(reason=SOLUTION_VOTE_STATE)
        .values('user_id')
        .annotate(bits=Sum('amount'))
        .filter(bits__gt=0)
        .order_by('-bits', 'user_id')
    )


@lru_cache(maxsize=4)
def _weekly_standings(monday, minute_bucket):
    # Reuse the same scores for the leaderboard and badges on author names.
    scores = list(_weekly_scores(monday))
    badges = {
        row['user_id']: next(
            (tier for cutoff, tier in WEEKLY_BADGE_TIERS if rank <= cutoff), WEEKLY_BADGE_FALLBACK,
        )
        for rank, row in enumerate(scores, start=1)
    }
    return scores, badges


def _current_weekly_standings():
    now = timezone.now()
    return _weekly_standings(_week_start(now), int(now.timestamp()) // 60)


def get_weekly_rank_badge(user_id):
    if user_id is None:
        return None
    _, badges = _current_weekly_standings()
    return badges.get(user_id)


def get_weekly_bits_leaderboard():
    ranked_cutoff = WEEKLY_BADGE_TIERS[-1][0]
    scores, _ = _current_weekly_standings()
    scores = scores[:ranked_cutoff]
    profiles = {
        profile.user_id: profile
        for profile in UserProfile.objects.select_related('user').filter(
            user_id__in=[row['user_id'] for row in scores],
        )
    }
    return [
        {
            'rank': rank,
            'bits': row['bits'],
            'user': profiles[row['user_id']].user,
            'name_color': name_color_hex(profiles[row['user_id']]),
        }
        for rank, row in enumerate(scores, start=1)
        if row['user_id'] in profiles
    ]


def _ranked_bits_profiles():
    return UserProfile.objects.filter(user__is_active=True, points__gt=0)


def get_bits_rank(user, profile):
    if not user.is_active or profile is None or profile.points <= 0:
        return None
    return _ranked_bits_profiles().filter(
        Q(points__gt=profile.points)
        | Q(points=profile.points, user_id__lt=user.pk)
    ).count() + 1


def get_bits_leaderboard():
    profiles = (
        _ranked_bits_profiles()
        .select_related('user')
        .order_by('-points', 'user_id')[:LEADERBOARD_SIZE]
    )
    return [
        {
            'rank': rank,
            'user': profile.user,
            'bits': profile.points,
            'name_color': name_color_hex(profile),
        }
        for rank, profile in enumerate(profiles, start=1)
    ]
