from django.db import models
from django.utils import timezone


class TiktokAuth(models.Model):
    shop_id = models.CharField(max_length=100, unique=True)
    access_token = models.TextField()
    refresh_token = models.TextField()
    token_expiry = models.DateTimeField()

    def __str__(self):
        return self.shop_id


class TiktokSkuMapping(models.Model):
    internal_sku = models.CharField(max_length=100)  # changed from ForeignKey(sku)
    tiktok_sku = models.CharField(max_length=100, unique=True)
    product_id = models.CharField(max_length=100)
    last_synced = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"{self.internal_sku} → {self.tiktok_sku}"
