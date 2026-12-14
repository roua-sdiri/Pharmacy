from django.urls import path

from . import views

urlpatterns = [
    path("ai/", views.ai_lab, name="ai_lab"),
    path("ai/status/", views.status, name="ai_status"),
    path("ai/retrain/", views.retrain, name="ai_retrain"),
    path("ai/reorder.csv", views.reorder_csv, name="ai_reorder_csv"),
]
