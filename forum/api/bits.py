from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from forum.serializers.user import safe_file_url
from forum.services.bits_services import (
    equip_name_color_service,
    get_bits_leaderboard,
    get_earning_rules,
    get_name_color_shop,
    purchase_name_color_service,
)


def _respond(result):
    if 'error' in result:
        return Response({'error': result['error']}, status=result.get('status', 400))
    return Response(result)


@api_view(['GET'])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def bits_shop_api(request):
    return Response({**get_name_color_shop(request.user), 'earning_rules': get_earning_rules()})


@api_view(['GET'])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def bits_leaderboard_api(request):
    return Response({
        'leaderboard': [
            {
                'rank': row['rank'],
                'bits': row['bits'],
                'name_color': row['name_color'],
                'user': {
                    'id': row['user'].id,
                    'username': row['user'].username,
                    'full_name': row['user'].get_full_name(),
                    'profile_picture_url': safe_file_url(row['user'].userprofile.profile_picture),
                },
            }
            for row in get_bits_leaderboard()
        ],
    })


@api_view(['POST'])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def purchase_name_color_api(request, color_key):
    return _respond(purchase_name_color_service(request.user, color_key))


@api_view(['POST'])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def equip_name_color_api(request):
    return _respond(equip_name_color_service(request.user, request.data.get('color', '')))
