from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from forum.services.bits_services import (
    equip_name_color_service,
    get_bits_leaderboard,
    get_bits_shop,
    get_earning_rules,
    get_weekly_bits_leaderboard,
    get_weekly_rank_guide,
    purchase_name_color_service,
    purchase_wolfkey_plus_service,
)


@login_required
def bits_page(request):
    context = {
        'shop': get_bits_shop(request.user),
        'leaderboard': get_bits_leaderboard()[:10],
        'weekly_leaderboard': get_weekly_bits_leaderboard()[:10],
        'weekly_rank_guide': get_weekly_rank_guide(),
        'earning_rules': get_earning_rules(),
    }
    return render(request, 'forum/bits.html', context)


def _finish(request, result):
    if 'error' in result:
        messages.error(request, result['error'])
    else:
        messages.success(request, result['message'])
    return redirect('bits')


@login_required
@require_POST
def purchase_name_color(request, color_key):
    return _finish(request, purchase_name_color_service(request.user, color_key))


@login_required
@require_POST
def equip_name_color(request):
    return _finish(request, equip_name_color_service(request.user, request.POST.get('color', '')))


@login_required
@require_POST
def purchase_wolfkey_plus(request):
    return _finish(request, purchase_wolfkey_plus_service(request.user))
