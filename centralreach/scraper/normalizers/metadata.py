"""
Normalizer for /crxapi/contacts/{id}/metadata.

Response: { "items": [ {id, order, name, description, isFilledIn,
                        metadataDefinitionAndValue: {type, inputValue?} }, ... ] }

We flatten each filled-in item into a {field_name: value} dict so the UI
can render it as a key/value list without needing to know CR's schema.
"""
from __future__ import annotations


def normalize_metadata(raw: dict) -> dict:
    items = raw.get('items') or []
    custom = {}
    for item in items:
        name = (item.get('name') or '').strip()
        if not name:
            continue
        defn = item.get('metadataDefinitionAndValue') or {}
        value = defn.get('inputValue')
        if value in (None, ''):
            # We keep the field even when empty, so the UI can show the defined
            # custom fields for a clinic's schema.
            value = None
        if name in custom:
            # CR allows duplicate-named custom fields (we saw "Behaviors of
            # Concern" twice on one record). Keep them all by suffixing.
            suffix = 2
            while f'{name} ({suffix})' in custom:
                suffix += 1
            custom[f'{name} ({suffix})'] = value
        else:
            custom[name] = value
    return {'custom_fields': custom}
