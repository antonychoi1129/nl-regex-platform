from rest_framework import serializers

from jobs.models import Job, UploadedFile


class UploadedFileSerializer(serializers.ModelSerializer):
    class Meta:
        model = UploadedFile
        fields = (
            "id",
            "original_name",
            "columns",
            "row_preview",
            "size_bytes",
            "created_at",
        )


class JobCreateSerializer(serializers.Serializer):
    """Validates the request that kicks off a replacement job."""

    file_id = serializers.UUIDField()
    operation = serializers.ChoiceField(
        choices=["replace", "transform", "extract"], default="replace"
    )
    nl_prompt = serializers.CharField(max_length=2000)
    # Used only for the "replace" operation; transform generates it via the LLM,
    # extract doesn't use it.
    replacement = serializers.CharField(max_length=512, allow_blank=True, required=False, default="")
    target_columns = serializers.ListField(
        child=serializers.CharField(max_length=256), allow_empty=False
    )
    # Optional per-job LLM routing; blank => default fallback chain.
    provider = serializers.CharField(max_length=64, required=False, allow_blank=True)
    model = serializers.CharField(max_length=128, required=False, allow_blank=True)

    def validate_provider(self, value):
        if not value:
            return value
        from llm.registry import available_providers

        if value.lower() not in available_providers():
            raise serializers.ValidationError(
                f"Unknown provider. Available: {available_providers()}"
            )
        return value.lower()

    def validate(self, attrs):
        try:
            uploaded = UploadedFile.objects.get(id=attrs["file_id"])
        except UploadedFile.DoesNotExist:
            raise serializers.ValidationError({"file_id": "Unknown file."})

        known = set(uploaded.columns)
        unknown = [c for c in attrs["target_columns"] if c not in known]
        if known and unknown:
            raise serializers.ValidationError(
                {"target_columns": f"Columns not in file: {unknown}"}
            )
        attrs["uploaded"] = uploaded
        return attrs


class JobSerializer(serializers.ModelSerializer):
    class Meta:
        model = Job
        fields = (
            "id",
            "status",
            "progress",
            "nl_prompt",
            "replacement_value",
            "operation",
            "target_columns",
            "regex_pattern",
            "provider",
            "model",
            "row_count",
            "error_message",
            "created_at",
            "updated_at",
        )
