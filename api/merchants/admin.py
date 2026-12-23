from django.contrib import admin

from .models import Category, Merchant, MerchantAlias

admin.site.register(Category)
admin.site.register(Merchant)
admin.site.register(MerchantAlias)
