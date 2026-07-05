from django.urls import path

from .views import (
    FileUploadView,
    JobCancelView,
    JobCreateView,
    JobDetailView,
    JobResultView,
    ProvidersView,
)

urlpatterns = [
    path("files", FileUploadView.as_view(), name="file-upload"),
    path("providers", ProvidersView.as_view(), name="providers"),
    path("jobs", JobCreateView.as_view(), name="job-create"),
    path("jobs/<uuid:job_id>", JobDetailView.as_view(), name="job-detail"),
    path("jobs/<uuid:job_id>/result", JobResultView.as_view(), name="job-result"),
    path("jobs/<uuid:job_id>/cancel", JobCancelView.as_view(), name="job-cancel"),
]
