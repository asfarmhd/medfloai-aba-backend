from __future__ import annotations

from datetime import date, timedelta

from rest_framework.views import APIView

from clinics.permissions import require_clinic_membership
from core.decorators import handle_errors, verify_token
from core.pagination import paginate, parse_page_params
from core.responses import build_response

from centralreach.models import CRAuthorizationSummary
from centralreach.serializers import CRAuthorizationSummarySerializer


class AuthorizationListView(APIView):
    """GET /api/clinics/<clinic_id>/authorizations/
       ?expiring_in_days=60&payor_name=Trillium&page=1&page_size=25

    The highest-value read endpoint in Phase 1: drives the
    "expiring-soon authorizations" dashboard that is the core product pitch.
    """

    @verify_token()
    @handle_errors
    def get(self, request, clinic_id: int):
        clinic = require_clinic_membership(request.user, clinic_id)

        qs = CRAuthorizationSummary.objects.filter(client__clinic=clinic).select_related('client')

        expiring_in_days = request.query_params.get('expiring_in_days')
        if expiring_in_days is not None:
            try:
                days = max(0, int(expiring_in_days))
                cutoff = date.today() + timedelta(days=days)
                qs = qs.filter(end_date__isnull=False, end_date__lte=cutoff)
            except (TypeError, ValueError):
                pass

        payor_name = (request.query_params.get('payor_name') or '').strip()
        if payor_name:
            qs = qs.filter(payor_name__iexact=payor_name)

        page, page_size = parse_page_params(request)
        items, meta = paginate(qs.order_by('end_date'), page, page_size)

        return build_response(
            {
                'authorizations': CRAuthorizationSummarySerializer(items, many=True).data,
                'last_synced_at': clinic.last_synced_at,
            },
            pagination=meta.to_dict(),
        )
