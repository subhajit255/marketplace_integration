# test_signature_detailed.py
import hashlib

app_secret = "2913ab82edc2022954f3dd33ee85c3fff8c93be3"
path = "/api/products/search"

params = {
    "access_token": "TTP_szy3KwAAAADJITaP6JnyhvZkYU6R6eDiKrEckOKg7C1am4vFzidMSMvF2ko8nZ0ENHua09DmDqJonKH31_KZGSc3HNbS9d8Yx4n7NkIo1eiDXxjDgVwSUaoRC0Ru4--D7W9mkRtcu28IsNDQhmRore8cfC4keoUnzRShTUz1RX_MSnfcfTr16Q",
    "app_key": "6hr0p1e33us3f",
    "shop_cipher": "TTP_t3unLgAAAAB2JbrgQcbWjORS1Yo2MtP-",
    "shop_id": "7495723283120622109",
    "timestamp": "1762458606",
    "version": "202212",
}

body = '{"page_number":1,"page_size":0}'

# Sort and build
sorted_params = sorted(params.items())

print("Sorted params:")
for k, v in sorted_params:
    print(f"  {k}: {v}")

query_string = "".join(f"{k}{v}" for k, v in sorted_params)

print(f"\nQuery string (length {len(query_string)}):")
print(query_string[:200])
print("...")

sign_string = f"{app_secret}{path}{query_string}{body}{app_secret}"

print(f"\nSign string (length {len(sign_string)}):")
print(sign_string[:100])
print("...")
print(sign_string[-100:])

signature = hashlib.sha256(sign_string.encode('utf-8')).hexdigest()

print(f"\nExpected:  456853182e0ac8a3dd56babc1efd6e7881114d198cb99c14475adbb2560d4f0a")
print(f"Generated: {signature}")
print(f"Match: {signature == '456853182e0ac8a3dd56babc1efd6e7881114d198cb99c14475adbb2560d4f0a'}")

# Let's also test without shop_cipher to see if that's the issue
params_no_cipher = {
    "access_token": "TTP_szy3KwAAAADJITaP6JnyhvZkYU6R6eDiKrEckOKg7C1am4vFzidMSMvF2ko8nZ0ENHua09DmDqJonKH31_KZGSc3HNbS9d8Yx4n7NkIo1eiDXxjDgVwSUaoRC0Ru4--D7W9mkRtcu28IsNDQhmRore8cfC4keoUnzRShTUz1RX_MSnfcfTr16Q",
    "app_key": "6hr0p1e33us3f",
    "shop_id": "7495723283120622109",
    "timestamp": "1762458606",
    "version": "202212",
}

sorted_params_no_cipher = sorted(params_no_cipher.items())
query_string_no_cipher = "".join(f"{k}{v}" for k, v in sorted_params_no_cipher)
sign_string_no_cipher = f"{app_secret}{path}{query_string_no_cipher}{body}{app_secret}"
signature_no_cipher = hashlib.sha256(sign_string_no_cipher.encode('utf-8')).hexdigest()

print(f"\n--- WITHOUT shop_cipher ---")
print(f"Expected:  456853182e0ac8a3dd56babc1efd6e7881114d198cb99c14475adbb2560d4f0a")
print(f"Generated: {signature_no_cipher}")
print(f"Match: {signature_no_cipher == '456853182e0ac8a3dd56babc1efd6e7881114d198cb99c14475adbb2560d4f0a'}")