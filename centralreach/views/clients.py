from __future__ import annotations

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.views import APIView

from clinics.permissions import require_clinic_membership
from core.decorators import handle_errors, verify_token
from core.pagination import paginate, parse_page_params
from core.responses import build_response

from centralreach.models import CentralReachClient
from centralreach.serializers import (
    CentralReachClientDetailSerializer,
    CentralReachClientListSerializer,
)


class ClientListView(APIView):
    """GET /api/clinics/<clinic_id>/clients/?page=&page_size=&search=&status="""

    @verify_token()
    @handle_errors
    def get(self, request, clinic_id: int):
        clinic = require_clinic_membership(request.user, clinic_id)

        qs = CentralReachClient.objects.filter(clinic=clinic)

        search = (request.query_params.get('search') or '').strip()
        if search:
            qs = qs.filter(
                Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(guardian_last_name__icontains=search)
                | Q(guardian_phone__icontains=search)
            )

        status_filter = (request.query_params.get('status') or '').strip()
        if status_filter:
            qs = qs.filter(status__iexact=status_filter)

        page, page_size = parse_page_params(request)
        items, meta = paginate(qs.order_by('last_name', 'first_name'), page, page_size)

        return build_response(
            {
                'clients': CentralReachClientListSerializer(items, many=True).data,
                'last_synced_at': clinic.last_synced_at,
            },
            pagination=meta.to_dict(),
        )


class ClientDetailView(APIView):
    """GET /api/clinics/<clinic_id>/clients/<client_id>/"""

    @verify_token()
    @handle_errors
    def get(self, request, clinic_id: int, client_id: int):
        clinic = require_clinic_membership(request.user, clinic_id)

        client = get_object_or_404(
            CentralReachClient.objects
                .select_related('metadata')
                .prefetch_related('insurances', 'auth_summaries', 'care_team'),
            pk=client_id, clinic=clinic,
        )
        return build_response({
            'client': CentralReachClientDetailSerializer(client).data,
            'last_synced_at': clinic.last_synced_at,
        })
