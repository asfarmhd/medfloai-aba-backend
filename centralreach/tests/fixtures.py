"""
Reusable fixtures drawn from the real `discovery/output/centralreach/` captures.

These are structural samples (keys + types) based on what we observed in live
CR traffic. They intentionally don't read from disk at test time — that keeps
the tests fast and deterministic and avoids the test suite tripping over
.gitignored discovery artifacts.
"""

CLIENT_BASICS_SAMPLE = {
    "contactBasics": {
        "id": "4836808",
        "firstName": "Adrian",
        "lastName": "Middlebrooks",
        "guardianFirstName": "Breunna",
        "guardianLastName": "Middlebrooks",
        "email": "236 N Oakley Dr Apt 13",
        "birthDateDay": "19",
        "birthDateMonth": "12",
        "birthDateYear": "2020",
        "gender": "Male",
        "contactType": "Client",
        "type": "client",
        "typeId": 20,
        "isActive": True,
        "phoneCell": "7068854586",
        "phoneHome": "",
    },
    "result": "OK",
    "failed": False,
}

INSURANCE_SAMPLE = {
    "contactId": 4836808,
    "insurances": [
        {
            "id": 3889344,
            "companyTypeId": 1,
            "insurancePlanId": 10108,
            "policyId": "222118545637",
            "label": "Amerigroup",
            "insuranceCompany": "Amerigroup Real Solutions",
            "insurancePlan": " Real Solutions",
            "hasAuthorization": "*",
            "selected": "",
            "coverageFrom": "2026-04-01",
            "lastVerificationStatusInfo": "Unverified",
            "organizationId": 1745655,
        }
    ],
    "result": "OK",
}

METADATA_SAMPLE = {
    "items": [
        {
            "id": 72323, "order": 2, "name": "Previous Therapy History",
            "isFilledIn": True, "groupName": "Other",
            "metadataDefinitionAndValue": {"type": "TextArea"},
        },
        {
            "id": 128692, "order": 19, "name": "State Tax ID",
            "isFilledIn": True, "groupName": "Other",
            "metadataDefinitionAndValue": {"type": "Input", "inputValue": "86-1811180"},
        },
        {
            "id": 72311, "order": 6, "name": "Behaviors of Concern",
            "isFilledIn": True, "groupName": "Other",
            "metadataDefinitionAndValue": {"type": "Input"},
        },
        {
            "id": 72312, "order": 8, "name": "Behaviors of Concern",   # intentional dup
            "isFilledIn": True, "groupName": "Other",
            "metadataDefinitionAndValue": {"type": "Input"},
        },
    ],
    "result": "OK",
}

AUTHORIZATION_BY_PAYOR_SAMPLE = {
    "payors": [
        {
            # Aggregate-total row with no PayorName — should be filtered out.
            "authUnits": None, "authWeeks": 664.14, "clients": 43,
        },
        {
            "Id": 27307, "PayorName": "Trillium Health Resources", "clients": 3,
            "authUnits": 500, "authUnitsRem": 312, "authUnitsWkd": 188,
            "authHours": 125.5, "authHoursRem": 78.0,
            "authAmount": 12500.00, "authAmountRem": 7800.00,
            "authWeeks": 52.57, "authMonths": 12.0,
        },
        {
            "Id": 7589, "PayorName": "Georgia Medicaid", "clients": 5,
            "authUnits": 800, "authUnitsRem": 600,
            "authWeeks": 65.29,
        },
    ],
    "result": "OK",
}

CLIENT_LIST_ROW = {
    "id": 4836808,
    "firstName": "Adrian",
    "lastName": "Middlebrooks",
    "guardianFirstName": "Breunna",
    "guardianLastName": "Middlebrooks",
    "isActive": 1,
    "type": "client",
}
