from django.shortcuts import render, redirect
from forum.services.search_services import search_posts, search_users

def search_results_new_page(request):
    query = request.GET.get('q', '')
    if query:
        posts_queryset = search_posts(request.user, query)
        users_queryset = search_users(request.user, query)

        posts = list(posts_queryset)
        
        context = {
            'analytics_profile_search': bool(query.strip()),
            'posts': posts,
            'users': users_queryset,
            'query': query
        }
        
        if request.user.is_authenticated:
            context['can_compare'] = True
            current_user_data = {
                'id': request.user.id,
                'username': request.user.username,
                'full_name': request.user.get_full_name(),
                'name_color': request.user.equipped_name_color,
                'school_email': getattr(request.user, 'school_email', ''),
                'profile_picture_url': request.user.userprofile.profile_picture.url if request.user.userprofile.profile_picture else None,
            }
            context['current_user_data'] = current_user_data
        else:
            context['can_compare'] = False
        
        return render(request, 'forum/search_results.html', context)
    return redirect('all_posts')
