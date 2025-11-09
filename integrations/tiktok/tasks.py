# from celery import shared_task
# from django.db import transaction
# from django.utils.timezone import make_aware
# from datetime import datetime

# from .services import get_access_token, get_tiktok_orders
# from ..models import so, so_line_item, customer, sku_to_tiktok_sku, sku

# @shared_task
# def process_tiktok_orders():
#     access_token = get_access_token()
#     if not access_token:
#         print("Failed to obtain TikTok access token.")
#         return

#     customer_obj = customer.objects.get(bussiness_name='TikTok')

#     existing_order_ids = set(so.objects.values_list('platform_order_number', flat=True))
#     accessory_skus = list(sku.objects.filter(accessory_type__isnull=False).values_list('sku', flat=True))

#     # Load TikTok SKU to internal SKU mappings
#     sku_mappings = sku_to_tiktok_sku.objects.all()
#     tiktok_to_internal_map = {m.tiktok_sku: m.sku for m in sku_mappings}

#     data = get_tiktok_orders(access_token)

#     orders = data.get("data", {}).get("orders", [])
#     print(f"Fetched {len(orders)} TikTok orders.")

#     for order in orders:
#         order_id = order["id"]
#         if order_id in existing_order_ids:
#             continue

#         try:
#             order_date = make_aware(datetime.fromisoformat(order["create_time"].replace("Z", "+00:00")))
#             total_amount = float(order.get("payment_info", {}).get("total_amount", 0))
#             shipping_cost = 0

#             with transaction.atomic():
#                 so_obj = so.objects.create(
#                     customer_id=customer_obj,
#                     platform="TikTok",
#                     notes="",
#                     order_created_by='System',
#                     status='Pending Shipping',
#                     platform_order_number=order_id,
#                     platform_created_date=order_date,
#                     ship_by_date=order_date,
#                     order_total=total_amount,
#                     shipping_cost_income=shipping_cost,
#                     applied_payment=True,
#                     canceled=False,
#                     verified=True
#                 )

#                 for line in order.get("line_items", []):
#                     tiktok_sku = line.get("sku_id")
#                     title = line.get("product_name")
#                     quantity = int(line.get("quantity", 1))
#                     price = float(line.get("price", 0))

#                     internal_sku = tiktok_to_internal_map.get(tiktok_sku, tiktok_sku)
#                     total = price * quantity

#                     so_line_item.objects.create(
#                         so_num=so_obj,
#                         price_per_unit=price,
#                         total_units=quantity,
#                         skus=internal_sku,
#                         model=title,
#                         manufacturer="",
#                         display_name=title,
#                         is_accessory=internal_sku in accessory_skus
#                     )

#                 print(f"TikTok order {order_id} processed successfully.")

#         except Exception as e:
#             print(f"Error processing TikTok order {order_id}: {e}")


from celery import shared_task
from .services import pull_orders, pull_products, update_inventory, update_price


@shared_task
def run_pull_orders():
    """Celery task to pull TikTok orders."""
    pull_orders()


@shared_task
def run_pull_products():
    """Celery task to pull TikTok products."""
    pull_products()


@shared_task
def run_update_inventory():
    """Celery task to update TikTok inventory."""
    update_inventory()


@shared_task
def run_update_price():
    """Celery task to update TikTok price."""
    update_price()
