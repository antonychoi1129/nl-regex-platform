from django.contrib import admin

from .models import Job, UploadedFile


@admin.register(UploadedFile)
class UploadedFileAdmin(admin.ModelAdmin):
    list_display = ("id", "original_name", "size_bytes", "created_at")


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ("id", "status", "progress", "nl_prompt", "created_at")
    list_filter = ("status",)
