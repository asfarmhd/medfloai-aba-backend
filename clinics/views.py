from __future__ import annotations

from rest_framework.views import APIView

from core.decorators import handle_errors, verify_token
from core.responses import build_response

from .permissions import user_clinics_queryset
from .serializers import ClinicSerializer


class ClinicListView(APIView):
    """GET /api/clinics/ — list the current user's clinics."""

    @verify_token()
    @handle_errors
    def get(self, request):
        clinics = user_clinics_queryset(request.user).select_related('organization')
        return build_response({'clinics': ClinicSerializer(clinics, many=True).data})
