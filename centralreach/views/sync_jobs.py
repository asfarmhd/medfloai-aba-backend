from __future__ import annotations

from django.shortcuts import get_object_or_404
from rest_framework.views import APIView

from clinics.permissions import require_clinic_membership
from core.decorators import handle_errors, verify_token
from core.responses import build_response

from centralreach.models import SyncJob
from centralreach.serializers import SyncJobSerializer


class SyncJobDetailView(APIView):
    """GET /api/sync-jobs/<job_id>/

    Frontend polls this after calling POST /sync/ to drive a progress UI.
    """

    @verify_token()
    @handle_errors
    def get(self, request, job_id: int):
        job = get_object_or_404(SyncJob.objects.select_related('clinic'), pk=job_id)
        require_clinic_membership(request.user, job.clinic_id)
        return build_response({'sync_job': SyncJobSerializer(job).data})
