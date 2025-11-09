from django.urls import path
from .views import (
    generate_auth_url_view,
    exchange_token_view,
    refresh_token_view,
    pull_orders_view,
    pull_products_view,
)

app_name = "tiktok"

urlpatterns = [
    # Authentication
    path("auth-url/", generate_auth_url_view, name="generate_tiktok_auth_url"),
    path("exchange-token/", exchange_token_view, name="exchange_tiktok_token"),  # Deprecated but kept for info
    path("refresh-token/", refresh_token_view, name="refresh_tiktok_token"),

    # Data fetch
    path("pull-orders/", pull_orders_view, name="pull_tiktok_orders"),
    path("pull-products/", pull_products_view, name="pull_tiktok_products"),
]
