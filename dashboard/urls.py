from django.urls import path
from django.views.generic import RedirectView
from . import views

urlpatterns = [
    path("", views.page, {"name": "cover"}, name="cover"),
    path("sales/", RedirectView.as_view(pattern_name="analytics"), {"name": "sales"}, name="sales"),
    path("stock/", RedirectView.as_view(pattern_name="analytics"), {"name": "inventory"}, name="stock"),
    path("customers/", RedirectView.as_view(pattern_name="analytics"), {"name": "customers"}, name="customers"),
    path("anomalies/", RedirectView.as_view(pattern_name="cover"), name="anomalies"),
    path("power-bi/", RedirectView.as_view(pattern_name="cover"), name="power_bi"),
    path("analytics/<str:name>/", views.analytics, name="analytics"),
    path("api/analytics/<str:name>/", views.analytics_api, name="analytics_api"),
    path("api/<str:name>/", views.api, name="api"),
]
