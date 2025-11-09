import os
import json
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .services import (
    pull_orders,
    pull_products,
    refresh_access_token,
    generate_auth_url
)

from dotenv import load_dotenv, set_key

load_dotenv()


@csrf_exempt
@require_http_methods(["GET"])
def generate_auth_url_view(request):
    """Generate TikTok seller authorization link"""
    try:
        redirect_uri = request.GET.get('redirect_uri', 'https://www.yywireless.com')
        auth_url = generate_auth_url(redirect_uri)

        return JsonResponse({
            "success": True,
            "auth_url": auth_url,
            "message": "Open this URL in browser and authorize the shop. After authorization, TikTok will display the access_token + refresh_token."
        })
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@csrf_exempt
@require_http_methods(["POST"])
def exchange_token_view(request):
    """
    This endpoint is no longer needed because TikTok US Partner Center
    now provides the access token directly after authorization.
    """
    return JsonResponse({
        "success": False,
        "message": "This method is deprecated. Please obtain Access Token & Refresh Token directly from TikTok Shop Partner Center and store in .env"
    }, status=410)


@csrf_exempt
@require_http_methods(["POST"])
def refresh_token_view(request):
    """Refresh expired access token and update .env"""
    try:
        result = refresh_access_token()

        if result.get("code") == 0:
            token_data = result["data"]

            env_file = os.path.join(os.path.dirname(__file__), '../.env')
            try:
                set_key(env_file, "TIKTOK_ACCESS_TOKEN", token_data["access_token"])
                set_key(env_file, "TIKTOK_REFRESH_TOKEN", token_data["refresh_token"])
            except:
                pass

        return JsonResponse({
            "success": result.get("code") == 0,
            "message": "Access token refreshed" if result.get("code") == 0 else result.get("message"),
            "data": result
        })

    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@csrf_exempt
def pull_products_view(request):
    """Fetch products with auto token refresh support"""
    try:
        data = pull_products()
        return JsonResponse({
            "success": data.get("code") == 0,
            "message": "Products fetched" if data.get("code") == 0 else data.get("message"),
            "data": data
        })
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@csrf_exempt
def pull_orders_view(request):
    """Fetch orders with auto token refresh support"""
    try:
        data = pull_orders()
        return JsonResponse({
            "success": data.get("code") == 0,
            "message": "Orders fetched" if data.get("code") == 0 else data.get("message"),
            "data": data
        })
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=500)
