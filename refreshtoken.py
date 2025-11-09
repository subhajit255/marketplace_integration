from celery import shared_task
from datetime import datetime
from django.utils.timezone import make_aware
from django.db import transaction
import os
import time
import hmac
import hashlib
import json
import urllib.parse
import requests
from dotenv import load_dotenv

load_dotenv()

TIKTOK_APP_KEY = os.getenv("TIKTOK_APP_KEY")
TIKTOK_APP_SECRET = os.getenv("TIKTOK_APP_SECRET")
TIKTOK_ACCESS_TOKEN = os.getenv("TIKTOK_ACCESS_TOKEN")
TIKTOK_REFRESH_TOKEN = os.getenv("TIKTOK_REFRESH_TOKEN")

# TikTok uses either shop_id OR shop_cipher depending on region
# For US: shop_id, For Global/ROW: shop_cipher
TIKTOK_SHOP_ID = os.getenv("TIKTOK_SHOP_ID", "")
TIKTOK_SHOP_CIPHER = os.getenv("TIKTOK_SHOP_CIPHER", "")

BASE_URL = "https://open-api.tiktokglobalshop.com"
AUTH_BASE_URL = "https://auth.tiktok-shops.com"
API_VERSION = "202309"


def generate_signature(api_path, params, app_secret):
    """
    Generate HMAC-SHA256 signature for TikTok Shop API
    Format: HMAC-SHA256(app_secret + api_path + sorted_params + app_secret)
    """
    sorted_items = sorted(params.items())
    concatenated = "".join(f"{k}{v}" for k, v in sorted_items)
    message = app_secret + api_path + concatenated + app_secret
    return hmac.new(
        key=app_secret.encode("utf-8"),
        msg=message.encode("utf-8"),
        digestmod=hashlib.sha256
    ).hexdigest()


def tiktok_request(api_path, method="POST", extra_params=None, body_data=None, access_token=None):
    """Generic TikTok API request handler"""
    timestamp = str(int(time.time()))
    
    params = {
        "app_key": TIKTOK_APP_KEY,
        "timestamp": timestamp,
        "version": API_VERSION
    }
    
    # Add shop_id or shop_cipher based on what's available
    if TIKTOK_SHOP_CIPHER:
        params["shop_cipher"] = TIKTOK_SHOP_CIPHER
    elif TIKTOK_SHOP_ID:
        params["shop_id"] = TIKTOK_SHOP_ID
    
    if extra_params:
        params.update(extra_params)
    
    # Generate signature (exclude access_token from signature)
    params["sign"] = generate_signature(api_path, params, TIKTOK_APP_SECRET)
    
    url = f"{BASE_URL}{api_path}?{urllib.parse.urlencode(params)}"
    token = access_token or TIKTOK_ACCESS_TOKEN
    
    headers = {
        "x-tts-access-token": token,
        "Content-Type": "application/json"
    }
    
    try:
        if method == "POST":
            if body_data:
                resp = requests.post(url, headers=headers, json=body_data, timeout=30)
            else:
                resp = requests.post(url, headers=headers, timeout=30)
        else:
            resp = requests.get(url, headers=headers, timeout=30)
        
        return resp.json()
    except requests.exceptions.Timeout:
        return {"code": -1, "error": "Request timeout"}
    except Exception as e:
        return {"code": -1, "error": str(e)}


def refresh_access_token():
    """Refresh expired access token"""
    global TIKTOK_ACCESS_TOKEN, TIKTOK_REFRESH_TOKEN
    
    url = f"{AUTH_BASE_URL}/api/v2/token/refresh"
    payload = {
        "app_key": TIKTOK_APP_KEY,
        "app_secret": TIKTOK_APP_SECRET,
        "refresh_token": TIKTOK_REFRESH_TOKEN,
        "grant_type": "refresh_token"
    }
    
    try:
        response = requests.post(url, json=payload, timeout=30)
        data = response.json()
        
        if data.get("code") == 0:
            token_data = data.get("data", {})
            TIKTOK_ACCESS_TOKEN = token_data.get('access_token')
            TIKTOK_REFRESH_TOKEN = token_data.get('refresh_token')
            print(f"✅ TikTok token refreshed successfully")
        
        return data
    except Exception as e:
        return {"code": -1, "error": str(e)}


def get_tiktok_orders(cursor=None):
    """Fetch orders from TikTok Shop"""
    api_path = "/order/202309/orders/search"
    
    # Get orders from last 30 days
    end_time = int(datetime.now().timestamp())
    start_time = end_time - (30 * 24 * 60 * 60)
    
    extra_params = {
        "page_size": 50,  # TikTok recommends max 50
        "sort_field": "create_time",
        "sort_order": 1,  # 1 = ascending, 2 = descending
    }
    
    # Use cursor for pagination if available
    if cursor:
        extra_params["cursor"] = cursor
    
    # Use timestamps for initial query
    if not cursor:
        extra_params["create_time_ge"] = start_time
        extra_params["create_time_lt"] = end_time
    
    return tiktok_request(api_path, method="POST", extra_params=extra_params)


def get_inventory():
    """
    Get inventory from your system
    Adapt this to your actual inventory system
    """
    try:
        from ..models import sku
        inventory = []
        skus = sku.objects.all()
        for s in skus:
            inventory.append({
                'sku': s.sku,
                'available': getattr(s, 'available_quantity', 0)
            })
        return inventory
    except Exception as e:
        print(f"Error getting inventory: {str(e)}")
        return []


@shared_task
def process_tiktok_orders():
    """
    Process TikTok orders and save to database
    Follows same logic as Walmart integration
    """
    from ..models import customer, so, so_line_item, sku_to_tiktok_sku, sku
    
    if not TIKTOK_ACCESS_TOKEN:
        print("❌ No TikTok access token found")
        return {"error": "No access token"}
    
    try:
        existing_order_ids = set(so.objects.filter(platform='TikTok').values_list('platform_order_number', flat=True))
        customer_obj, created = customer.objects.get_or_create(
            bussiness_name='TikTok',
            defaults={'customer_type': 'Marketplace'}
        )
        
        processed_orders = 0
        added_orders = 0
        errored_orders = 0
        
        # Load accessory SKUs
        accessory_skus = list(sku.objects.filter(accessory_type__isnull=False).values_list('sku', flat=True))
        
        # Load inventory cache
        cached_inventory = get_inventory()
        inventory_map = {item['sku']: item['available'] for item in cached_inventory}
        
        # Load TikTok SKU to internal SKU mappings
        sku_mappings = sku_to_tiktok_sku.objects.all()
        tiktok_to_internal_map = {}
        for mapping in sku_mappings:
            tiktok_to_internal_map.setdefault(mapping.tiktok_sku, []).append(mapping.sku)
        
        cursor = None
        has_more = True
        
        while has_more:
            data = get_tiktok_orders(cursor)
            
            # Handle token expiration
            if data.get("code") == 105002:
                print("⚠️ Token expired, refreshing...")
                refresh_result = refresh_access_token()
                if refresh_result.get("code") == 0:
                    data = get_tiktok_orders(cursor)
                else:
                    print("❌ Failed to refresh TikTok token")
                    break
            
            if data.get("code") != 0:
                print(f"❌ TikTok API Error {data.get('code')}: {data.get('message')}")
                break
            
            response_data = data.get('data', {})
            orders = response_data.get('orders', [])
            
            if not orders:
                break
            
            for order in orders:
                order_id = order.get('id') or order.get('order_id')
                processed_orders += 1
                
                if order_id in existing_order_ids:
                    continue
                
                try:
                    # Parse timestamps
                    create_time = order.get('create_time', 0)
                    delivery_sla = order.get('delivery_sla', 0)
                    
                    order_date = datetime.fromtimestamp(create_time) if create_time else datetime.now()
                    ship_by_date = datetime.fromtimestamp(delivery_sla) if delivery_sla else datetime.now()
                    
                    order_date = make_aware(order_date)
                    ship_by_date = make_aware(ship_by_date)
                    
                    # Calculate totals
                    payment_info = order.get('payment_info', {})
                    total_amount = float(payment_info.get('total_amount', 0) or 0)
                    shipping_fee = float(payment_info.get('shipping_fee', 0) or 0)
                    
                    with transaction.atomic():
                        # Auto-verify orders under $1500
                        verified = total_amount <= 1500
                        
                        so_obj = so.objects.create(
                            customer_id=customer_obj,
                            platform="TikTok",
                            notes="",
                            order_created_by='System',
                            status='Pending Shipping',
                            platform_order_number=order_id,
                            platform_created_date=order_date,
                            ship_by_date=ship_by_date,
                            order_total=total_amount,
                            shipping_cost_income=shipping_fee,
                            applied_payment=True,
                            canceled=False,
                            verified=verified
                        )
                        
                        # Process line items
                        line_items = order.get('line_items', [])
                        
                        for line_item in line_items:
                            # TikTok uses different field names
                            tiktok_sku = line_item.get('seller_sku', '') or line_item.get('sku_id', '')
                            title = line_item.get('product_name', '') or line_item.get('display_name', '')
                            quantity = int(line_item.get('quantity', 1) or 1)
                            
                            # Price might be in different fields
                            price_info = line_item.get('sale_price', 0) or line_item.get('sku_sale_price', 0)
                            if isinstance(price_info, dict):
                                price = float(price_info.get('amount', 0))
                            else:
                                price = float(price_info or 0)
                            
                            # Get mapped internal SKUs
                            internal_skus = tiktok_to_internal_map.get(tiktok_sku, [])
                            
                            # Find the one with highest available inventory
                            best_internal_sku = None
                            max_qty = -1
                            for internal_sku in internal_skus:
                                qty = inventory_map.get(internal_sku, 0)
                                if qty > max_qty:
                                    max_qty = qty
                                    best_internal_sku = internal_sku
                            
                            # Fallback to first mapped SKU if all are zero
                            if not best_internal_sku and internal_skus:
                                best_internal_sku = internal_skus[0]
                            
                            # FINAL fallback to the TikTok SKU itself
                            if not best_internal_sku:
                                best_internal_sku = tiktok_sku
                            
                            # Split title for manufacturer/model
                            middle_index = len(title) // 2
                            manufacturer = title[:middle_index]
                            model = title[middle_index:]
                            
                            is_accessory = best_internal_sku in accessory_skus
                            
                            so_line_item.objects.create(
                                so_num=so_obj,
                                price_per_unit=price,
                                total_units=quantity,
                                skus=best_internal_sku,
                                model=model,
                                manufacturer=manufacturer,
                                display_name=title,
                                is_accessory=is_accessory
                            )
                        
                        added_orders += 1
                
                except Exception as e:
                    errored_orders += 1
                    print(f"❌ Error processing TikTok order {order_id}: {str(e)}")
            
            # Check for more pages
            cursor = response_data.get('next_cursor')
            has_more = response_data.get('has_more', False)
            
            if not has_more or not cursor:
                break
        
        print(f"✅ TikTok Orders - Processed: {processed_orders}, Added: {added_orders}, Errored: {errored_orders}")
        return {
            "processed": processed_orders,
            "added": added_orders,
            "errored": errored_orders
        }
    
    except Exception as e:
        print(f"❌ Fatal error in process_tiktok_orders: {str(e)}")
        return {"error": str(e)}


@shared_task
def sync_tiktok_products():
    """Sync TikTok products to cache for mapping tool"""
    from ..models import tiktok_product_cache
    
    api_path = "/product/202309/products/search"
    page_number = 1
    cached_count = 0
    has_more = True
    
    while has_more:
        extra_params = {
            "page_number": page_number,
            "page_size": 100
        }
        
        data = tiktok_request(api_path, method="POST", extra_params=extra_params)
        
        # Handle token expiration
        if data.get("code") == 105002:
            refresh_result = refresh_access_token()
            if refresh_result.get("code") == 0:
                data = tiktok_request(api_path, method="POST", extra_params=extra_params)
            else:
                break
        
        if data.get("code") != 0:
            print(f"❌ TikTok API Error: {data.get('message')}")
            break
        
        response_data = data.get("data", {})
        products = response_data.get("products", [])
        
        if not products:
            break
        
        for product in products:
            try:
                product_id = product.get('id')
                skus = product.get('skus', [{}])
                first_sku = skus[0] if skus else {}
                
                # Extract price
                price_data = first_sku.get('price', {})
                if isinstance(price_data, dict):
                    price = float(price_data.get('amount', 0))
                else:
                    price = float(price_data or 0)
                
                # Extract stock
                stock_infos = first_sku.get('stock_infos', [{}])
                stock = stock_infos[0].get('available_stock', 0) if stock_infos else 0
                
                tiktok_product_cache.objects.update_or_create(
                    product_id=product_id,
                    defaults={
                        'product_name': product.get('title', '') or product.get('product_name', ''),
                        'seller_sku': first_sku.get('seller_sku', ''),
                        'product_status': product.get('status', ''),
                        'price': price,
                        'stock': stock,
                        'raw_data': product
                    }
                )
                cached_count += 1
            except Exception as e:
                print(f"❌ Error caching product {product.get('id')}: {str(e)}")
        
        # Check if there are more pages
        has_more = response_data.get("has_more", False)
        total = response_data.get("total", 0)
        
        if not has_more or (page_number * 100 >= total):
            break
        
        page_number += 1
    
    print(f"✅ TikTok Products - Cached: {cached_count}")
    return {"cached": cached_count}


@shared_task
def update_tiktok_inventory(sku_updates):
    """
    Bulk update TikTok inventory - optimized for 200 SKUs every 5 mins
    sku_updates: [{"product_id": "123", "sku_id": "456", "quantity": 10}, ...]
    """
    api_path = "/product/202309/stocks/update"
    results = []
    batch_size = 20  # TikTok allows 20 products per request
    
    for i in range(0, len(sku_updates), batch_size):
        batch = sku_updates[i:i + batch_size]
        
        stock_updates = []
        for item in batch:
            stock_updates.append({
                "product_id": item.get("product_id"),
                "skus": [{
                    "id": item.get("sku_id"),
                    "stock_infos": [{
                        "available_stock": item.get("quantity"),
                        "warehouse_id": item.get("warehouse_id", "")
                    }]
                }]
            })
        
        body_data = {"product_stocks": stock_updates}
        result = tiktok_request(api_path, method="POST", body_data=body_data)
        
        # Handle token expiration
        if result.get("code") == 105002:
            refresh_result = refresh_access_token()
            if refresh_result.get("code") == 0:
                result = tiktok_request(api_path, method="POST", body_data=body_data)
        
        results.append({
            "batch": i // batch_size + 1,
            "success": result.get("code") == 0,
            "result": result
        })
    
    success_count = sum(1 for r in results if r.get("success"))
    print(f"✅ TikTok Inventory Update - {success_count}/{len(results)} batches successful")
    
    return results


@shared_task
def update_tiktok_prices(sku_updates):
    """
    Bulk update TikTok prices - optimized for 200 SKUs every 5 mins
    sku_updates: [{"product_id": "123", "sku_id": "456", "price": 99.99}, ...]
    """
    api_path = "/product/202309/prices/update"
    results = []
    batch_size = 20  # TikTok allows 20 products per request
    
    for i in range(0, len(sku_updates), batch_size):
        batch = sku_updates[i:i + batch_size]
        
        price_updates = []
        for item in batch:
            price_updates.append({
                "product_id": item.get("product_id"),
                "skus": [{
                    "id": item.get("sku_id"),
                    "price": {
                        "amount": str(item.get("price")),
                        "currency": "USD"
                    }
                }]
            })
        
        body_data = {"product_prices": price_updates}
        result = tiktok_request(api_path, method="POST", body_data=body_data)
        
        # Handle token expiration
        if result.get("code") == 105002:
            refresh_result = refresh_access_token()
            if refresh_result.get("code") == 0:
                result = tiktok_request(api_path, method="POST", body_data=body_data)
        
        results.append({
            "batch": i // batch_size + 1,
            "success": result.get("code") == 0,
            "result": result
        })
    
    success_count = sum(1 for r in results if r.get("success"))
    print(f"✅ TikTok Price Update - {success_count}/{len(results)} batches successful")
    
    return results