import os
import time
import hmac
import hashlib
import json
import urllib.parse
import requests
from dotenv import load_dotenv

load_dotenv()

# -------------------------
# ENV VARIABLES
# -------------------------
TIKTOK_APP_KEY = os.getenv("TIKTOK_APP_KEY")
TIKTOK_APP_SECRET = os.getenv("TIKTOK_APP_SECRET")
TIKTOK_ACCESS_TOKEN = os.getenv("TIKTOK_ACCESS_TOKEN")
TIKTOK_REFRESH_TOKEN = os.getenv("TIKTOK_REFRESH_TOKEN")
TIKTOK_SHOP_ID = os.getenv("TIKTOK_SHOP_ID")

# -------------------------
# REGION + API ENDPOINTS
# -------------------------
BASE_URL = "https://open-api.tiktokshop.com"        # ✅ US API Base
AUTH_BASE_URL = "https://auth.tiktokshop.com"       # ✅ Token refresh Base

PRODUCTS_API_PATH = "/product/202309/products/search"
ORDERS_API_PATH = "/order/202309/orders/search"
API_VERSION = "202309"


# -------------------------
# SIGNATURE
# -------------------------
def generate_signature(api_path, params, app_secret):
    """
    TikTok US Signature Rule:
    sign = HMAC_SHA256(app_secret + api_path + sorted(key+value) + app_secret)
    """
    sorted_items = sorted(params.items())
    concatenated = "".join(f"{k}{v}" for k, v in sorted_items)
    raw = app_secret + api_path + concatenated + app_secret

    return hmac.new(
        key=app_secret.encode("utf-8"),
        msg=raw.encode("utf-8"),
        digestmod=hashlib.sha256
    ).hexdigest()


# -------------------------
# TOKEN REFRESH
# -------------------------
def refresh_access_token():
    global TIKTOK_ACCESS_TOKEN, TIKTOK_REFRESH_TOKEN

    url = f"{AUTH_BASE_URL}/api/v2/token/refresh"
    payload = {
        "app_key": TIKTOK_APP_KEY,
        "app_secret": TIKTOK_APP_SECRET,
        "refresh_token": TIKTOK_REFRESH_TOKEN,
        "grant_type": "refresh_token"
    }

    print("\n🔄 Refreshing TikTok Access Token...")
    resp = requests.post(url, json=payload)
    data = resp.json()
    print("🔍 Raw Refresh Response:", json.dumps(data, indent=2))

    if data.get("code") == 0:
        token_data = data["data"]
        TIKTOK_ACCESS_TOKEN = token_data["access_token"]
        TIKTOK_REFRESH_TOKEN = token_data["refresh_token"]

        # Update in-memory environment
        os.environ["TIKTOK_ACCESS_TOKEN"] = TIKTOK_ACCESS_TOKEN
        os.environ["TIKTOK_REFRESH_TOKEN"] = TIKTOK_REFRESH_TOKEN

        print(f"\nACCESS TOKEN:\n{TIKTOK_ACCESS_TOKEN}")
        print(f"\nREFRESH TOKEN:\n{TIKTOK_REFRESH_TOKEN}")
    else:
        print("ERROR REFRESHING TOKEN: {data.get('message')}")

    return data

def generate_auth_url(redirect_uri):
    params = {
        "app_key": TIKTOK_APP_KEY,
        "state": f"state_{int(time.time())}",
        "redirect_uri": redirect_uri
    }
    return "https://services.us.tiktokshop.com/open/authorize?" + urllib.parse.urlencode(params)


# -------------------------
# CORE REQUEST METHOD
# -------------------------
def call_tiktok_api(api_path, body_params):
    timestamp = str(int(time.time()))

    params = {
        "app_key": TIKTOK_APP_KEY,
        "timestamp": timestamp,
        "shop_id": TIKTOK_SHOP_ID,
        "version": API_VERSION
    }

    # Generate signature (do NOT include token in signature)
    params["sign"] = generate_signature(api_path, params, TIKTOK_APP_SECRET)

    url = f"{BASE_URL}{api_path}?{urllib.parse.urlencode(params)}"
    headers = {
        "Content-Type": "application/json",
        "x-tts-access-token": TIKTOK_ACCESS_TOKEN  # ✅ Token ALWAYS in header
    }

    print("POST ->>", url)
    response = requests.post(url, json=body_params, headers=headers)
    data = response.json()
    print("RESPONSE -->", json.dumps(data, indent=2))

    # If token expired → refresh + retry
    if data.get("code") == 105002:
        print("Token expired → Refreshing...")
        refresh_access_token()
        headers["x-tts-access-token"] = TIKTOK_ACCESS_TOKEN  # update token
        response = requests.post(url, json=body_params, headers=headers)
        data = response.json()
        print("RETRY RESPONSE →", json.dumps(data, indent=2))

    return data


# -------------------------
# PUBLIC FUNCTIONS
# -------------------------
def pull_products():
    """Fetch product list"""
    body = {"page_number": 1, "page_size": 50}
    return call_tiktok_api(PRODUCTS_API_PATH, body)


def pull_orders():
    """Fetch orders"""
    body = {"page_number": 1, "page_size": 50}
    return call_tiktok_api(ORDERS_API_PATH, body)


def update_inventory():
    return {"message": "Inventory update logic will be added later"}


def update_price():
    return {"message": "Price update logic will be added later"}
