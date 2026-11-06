"""Contract test between the frontend and backend.

frontend/src/api.ts calls a fixed set of (method, path) endpoints. If one
of them is renamed or removed on the backend without updating the
frontend (or vice versa), the UI breaks silently - fetch failures surface
as a generic error banner, not a clear "endpoint missing" signal. This
test encodes that set explicitly, mirroring every requestJson() call in
api.ts, and checks it against the real FastAPI-generated OpenAPI schema.

This list must be kept in sync by hand when api.ts changes - there is no
TypeScript parser here, just a literal mirror of what it calls.
"""

from ai_software_engineer.api.app import app

# (method, OpenAPI path template) pairs, one per requestJson() call in
# frontend/src/api.ts.
_FRONTEND_CONTRACT = [
    ("GET", "/repositories"),
    ("POST", "/repositories"),
    ("DELETE", "/repositories/{repository_id}"),
    ("POST", "/repositories/{repository_id}/index"),
    ("GET", "/repositories/{repository_id}/index"),
    ("DELETE", "/repositories/{repository_id}/index"),
    ("GET", "/repositories/{repository_id}/jobs"),
    ("GET", "/repositories/{repository_id}/files"),
    ("GET", "/repositories/{repository_id}/files/{file_path}"),
    ("GET", "/repositories/{repository_id}/symbols"),
    ("GET", "/repositories/{repository_id}/stats"),
    ("GET", "/repositories/{repository_id}/dependencies"),
    ("POST", "/repositories/{repository_id}/ask"),
    ("POST", "/repositories/{repository_id}/query"),
    ("GET", "/repositories/{repository_id}/graph"),
]


def test_every_frontend_endpoint_exists_in_the_backend_schema() -> None:
    schema = app.openapi()

    missing = [
        (method, path)
        for method, path in _FRONTEND_CONTRACT
        if (path_item := schema["paths"].get(path)) is None
        or method.lower() not in path_item
    ]

    assert missing == []


# Endpoints the backend serves with no frontend consumer, by design.
# Anything showing up here that isn't a deliberate exemption like these
# means api.ts forgot to call a new endpoint, or the contract list above
# wasn't updated for it.
_BACKEND_ONLY_ENDPOINTS = {
    # The UI gets by with GET /repositories (the list) plus locally-
    # patched state instead of ever fetching a single repository by id.
    ("GET", "/repositories/{repository_id}"),
    # Operational maintenance action with no UI control - triggered
    # manually or by an external scheduler, not from the app itself.
    ("POST", "/maintenance/cleanup-orphaned-clones"),
}


def test_the_contract_list_itself_is_not_missing_a_real_endpoint() -> None:
    schema = app.openapi()
    contract_pairs = {(method.upper(), path) for method, path in _FRONTEND_CONTRACT}

    actual_pairs = {
        (method.upper(), path)
        for path, operations in schema["paths"].items()
        for method in operations
        if path not in {"/health", "/metrics"}
    }

    unaccounted = actual_pairs - contract_pairs - _BACKEND_ONLY_ENDPOINTS
    assert unaccounted == set()
