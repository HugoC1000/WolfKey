from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from forum.models import BitsAward, NameColorUnlock, Post, PostView, UserProfile
from forum.services.results import service_error

Reason = BitsAward.Reason

BITS_FOR = {
    Reason.POST: 2,
    Reason.SOLUTION: 3,
    Reason.COMMENT: 1,
    Reason.POST_UPVOTE: 1,
    Reason.POST_REPLY: 1,
    Reason.POST_VIEWS: 1,
    Reason.ACCEPTED_SOLUTION: 5,
}

POST_BONUS_CAPS = {
    Reason.POST_UPVOTE: 8,
    Reason.POST_REPLY: 5,
    Reason.POST_VIEWS: 2,
}

READERS_PER_VIEW_BONUS = 10

NAME_COLORS = {
    'crimson': ('Crimson', '#DC2626', 10),
    'tangerine': ('Tangerine', '#EA580C', 10),
    'emerald': ('Emerald', '#059669', 15),
    'ocean': ('Ocean', '#0284C7', 15),
    'violet': ('Violet', '#7C3AED', 20),
    'rose': ('Rose', '#DB2777', 20),
    'gold': ('Gold', '#CA8A04', 25),
}

LEADERBOARD_SIZE = 20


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
            UserProfile.objects.filter(user_id=award.user_id).update(points=F('points') - award.amount)
        BitsAward.objects.filter(id__in=[award.id for award in awards]).update(reversed_at=timezone.now())


def _is_other_user(user, post):
    return user is not None and user.is_authenticated and post.author_id not in (None, user.id)


def award_post_created(post):
    _grant(post.author, Reason.POST, f'post:{post.id}', post=post)


def award_solution_created(solution):
    post = solution.post
    _grant(solution.author, Reason.SOLUTION, f'solution:{solution.id}', post=post, solution=solution)
    if _is_other_user(solution.author, post):
        _grant_post_bonus(post, Reason.POST_REPLY, f'post_reply:{post.id}:{solution.author_id}', solution=solution)


def award_comment_created(comment):
    solution = comment.solution
    post = solution.post
    _grant(comment.author, Reason.COMMENT, f'comment:{comment.id}', post=post, solution=solution, comment=comment)
    if _is_other_user(comment.author, post):
        _grant_post_bonus(post, Reason.POST_REPLY, f'post_reply:{post.id}:{comment.author_id}', comment=comment)


def award_post_upvote(post, voter):
    if _is_other_user(voter, post):
        _grant_post_bonus(post, Reason.POST_UPVOTE, f'post_upvote:{post.id}:{voter.id}')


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
    return [
        {
            'reason': reason.value,
            'label': reason.label,
            'bits': BITS_FOR[reason],
            'cap_per_post': POST_BONUS_CAPS.get(reason),
        }
        for reason in Reason
    ]


def get_bits_leaderboard():
    profiles = (
        UserProfile.objects
        .filter(user__is_active=True, points__gt=0)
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
