from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from forum.services.bits_services import get_bits_leaderboard, get_bits_rank
from forum.services.feed_services import get_all_posts, get_user_posts
from forum.views.greetings import get_random_greeting


@login_required
def for_you(request):
    page = request.GET.get('page', 1)
    query = request.GET.get('q', '')

    # Keep the web home feed aligned with the mobile Home screen, which uses
    # the global all-posts feed rather than personalized course filtering.
    page_obj = get_all_posts(request.user, query, page)
    posts = list(page_obj.object_list)
    profile = getattr(request.user, 'userprofile', None)
    has_schedule_block = profile is not None and any(
        getattr(profile, f'{block}_id')
        for block in ('block_1A', 'block_1B', 'block_1D', 'block_1E',
                      'block_2A', 'block_2B', 'block_2C', 'block_2D', 'block_2E')
    )
    school_timezone = "America/Vancouver"
    today = datetime.now(ZoneInfo(school_timezone)).date()
    next_school_day = today + timedelta(days=1)
    schedule_title = "Tomorrow's Schedule"
    weekday = next_school_day.weekday()
    if weekday >= 5:
        next_school_day += timedelta(days=7 - weekday)
        schedule_title = "Monday's Schedule"

    monday = today - timedelta(days=today.weekday())
    return render(request, 'forum/for_you.html', {
        'week_dates': [monday + timedelta(days=offset) for offset in range(5)],
        'bits_leaders': get_bits_leaderboard()[:10],
        'bits_rank': get_bits_rank(request.user, profile),
        'posts': posts,
        'greeting': get_random_greeting(request.user.first_name, user_timezone=school_timezone),
        'today_iso': today.isoformat(),
        'tomorrow_iso': next_school_day.isoformat(),
        'schedule_title': schedule_title,
        'show_schedule_upload': not has_schedule_block,
    })

def all_posts(request):
    query = request.GET.get('q', '')
    page = request.GET.get('page', 1)
    page_obj = get_all_posts(request.user, query, page)
    posts = list(page_obj.object_list)
    return render(request, 'forum/all_posts.html', {
        'posts': posts,
        'query': query,
        'page_obj': page_obj
    })

def all_posts_fragment(request):
    query = request.GET.get('q', '')
    page = request.GET.get('page', 1)
    page_obj = get_all_posts(request.user, query, page)
    return render(request, 'forum/components/post_list.html', {
        'posts': list(page_obj.object_list),
        'page_obj': page_obj,
    })

@login_required
def my_posts(request):
    page_obj = get_user_posts(request.user)
    posts = list(page_obj.object_list)
    return render(request, 'forum/my_posts.html', {
        'posts': posts,
        'page_obj': page_obj
    })
