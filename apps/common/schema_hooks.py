"""
drf-spectacular postprocessing hook making openapi.yaml 100% Postman-compatible.

Fixes common Postman OpenAPI 3.0 import issues that trigger HTTP 400 Bad Request:
1. Converts `examples` (plural) into singular `example` on media types and parameters,
   which Postman's OpenAPI importer uses directly instead of generating "<string>" / "<email>" placeholders.
2. Attaches realistic, valid `example` payloads to every `*Request` schema so Postman generates
   valid JSON in BOTH "Schema" and "Example" generation modes.
3. Replaces untyped `{}` JSONField schemas with explicit array/object schemas.
"""

from copy import deepcopy

REQUEST_SCHEMA_EXAMPLES = {
    "LoginRequest": {
        "email": "admin@kisiiuniversity.ac.ke",
        "password": "Admin@12345",
    },
    "RegisterRequest": {
        "email": "student.demo@kisiiuniversity.ac.ke",
        "username": "student_demo",
        "first_name": "Jane",
        "last_name": "Wanjiku",
        "reg_no": "IN13/00555/24",
        "phone_number": "0712345678",
        "password": "Student@12345",
        "password_confirm": "Student@12345",
    },
    "TokenRefreshRequest": {
        "refresh": "paste_your_refresh_token_here",
    },
    "LogoutRequest": {
        "refresh": "paste_your_refresh_token_here",
    },
    "ChangePasswordRequest": {
        "old_password": "Admin@12345",
        "new_password": "NewAdmin@12345",
    },
    "OAuth2TokenRequestRequest": {
        "grant_type": "password",
        "username": "admin@kisiiuniversity.ac.ke",
        "password": "Admin@12345",
    },
    "OAuth2ClientCreateRequest": {
        "name": "Library Frontend App",
        "allowed_grants": ["client_credentials", "password", "refresh_token"],
        "scopes": ["read", "write"],
    },
    "APIKeyCreateRequest": {
        "name": "Library Kiosk Scanner",
        "scopes": ["catalog:read", "loans:write"],
    },
    "AdminUserWriteRequest": {
        "email": "new.librarian@kisiiuniversity.ac.ke",
        "username": "new_librarian",
        "first_name": "Grace",
        "last_name": "Moraa",
        "role": "librarian",
        "phone_number": "0712000999",
        "password": "Librarian@12345",
    },
    "PatchedAdminUserWriteRequest": {
        "role": "librarian",
        "is_active": True,
    },
    "PatchedUserRequest": {
        "first_name": "System",
        "last_name": "Administrator",
        "phone_number": "0712345678",
    },
    "CategoryRequest": {
        "name": "Artificial Intelligence",
        "description": "Machine learning, neural networks, and NLP textbooks.",
        "dewey_code": "006.3",
    },
    "PatchedCategoryRequest": {
        "description": "Updated subject classification description.",
    },
    "AuthorRequest": {
        "first_name": "Ian",
        "last_name": "Goodfellow",
        "biography": "Machine learning researcher and author of Deep Learning.",
        "nationality": "American",
        "birth_year": 1985,
    },
    "PatchedAuthorRequest": {
        "nationality": "American",
    },
    "BookWriteRequest": {
        "isbn": "9780262035613",
        "title": "Deep Learning",
        "subtitle": "Adaptive Computation and Machine Learning",
        "description": "Comprehensive textbook on deep neural networks and representation learning.",
        "publisher": "MIT Press",
        "publication_year": 2016,
        "edition": "1st",
        "language": "English",
        "page_count": 800,
        "total_copies": 3,
        "available_copies": 3,
        "shelf_location": "CS-AI01",
        "status": "available",
        "tags": ["ai", "deep-learning", "computer-science"],
    },
    "PatchedBookWriteRequest": {
        "shelf_location": "CS-AI02",
        "tags": ["ai", "machine-learning"],
    },
    "AdjustCopiesRequest": {
        "delta": 2,
        "reason": "New semester restock",
    },
    "MemberCreateRequest": {
        "email": "member.test@kisiiuniversity.ac.ke",
        "password": "Student@12345",
        "first_name": "Daniel",
        "last_name": "Munywoki",
        "reg_no": "IN13/00024/24",
        "member_type": "student",
        "faculty": "School of Information Science and Technology",
        "department": "Computing Sciences",
        "phone_number": "0712345679",
    },
    "MemberRequest": {
        "member_type": "student",
        "faculty": "School of Information Science and Technology",
        "department": "Computing Sciences",
        "phone_number": "0712345678",
        "address": "Kisii University Main Campus",
    },
    "PatchedMemberRequest": {
        "phone_number": "0712345678",
        "address": "Kisii University Main Campus",
    },
    "MemberSuspendRequest": {
        "reason": "Overdue unreturned reference book",
    },
    "MemberActivateRequest": {
        "extend_days": 365,
    },
    "LoanBorrowRequest": {
        "book_id": "00000000-0000-0000-0000-000000000000",
        "member_id": "00000000-0000-0000-0000-000000000000",
        "loan_days": 14,
        "notes": "Standard semester loan",
    },
    "LoanReturnRequest": {
        "condition": "good",
        "damage_fee": "0.00",
        "notes": "Returned in good condition",
    },
    "LoanRenewRequest": {
        "extra_days": 7,
    },
    "ReservationCreateRequest": {
        "book_id": "00000000-0000-0000-0000-000000000000",
        "member_id": "00000000-0000-0000-0000-000000000000",
        "notes": "Hold for exam prep",
    },
    "FineRequest": {
        "member": "00000000-0000-0000-0000-000000000000",
        "amount": "100.00",
        "currency": "KES",
        "reason": "overdue",
        "notes": "5 days overdue at KES 20/day",
    },
    "FinePayRequest": {
        "amount": "100.00",
        "reference": "CASH-REC-001",
        "notes": "Paid at library circulation desk",
    },
    "FineWaiveRequest": {
        "reason": "Medical excuse approved by chief librarian",
    },
    "STKPushInitiateRequest": {
        "fine_id": "00000000-0000-0000-0000-000000000000",
        "phone_number": "0712345678",
        "amount": "100.00",
    },
    "MpesaCallbackWebhookRequest": {
        "Body": {
            "stkCallback": {
                "MerchantRequestID": "MRQ-EXAMPLE123",
                "CheckoutRequestID": "ws_CO_EXAMPLE123",
                "ResultCode": 0,
                "ResultDesc": "The service request is processed successfully.",
                "CallbackMetadata": {
                    "Item": [
                        {"Name": "Amount", "Value": 100.0},
                        {"Name": "MpesaReceiptNumber", "Value": "SLK90MPESA1"},
                        {"Name": "PhoneNumber", "Value": 254712345678},
                    ]
                },
            }
        }
    },
    "ISBNImportRequestRequest": {
        "total_copies": 3,
        "shelf_location": "CS-B04",
    },
    "MockStudentRecordRequest": {
        "reg_no": "IN13/00888/24",
        "full_name": "Sample Verified Student",
        "email": "sample.student@kisiiuniversity.ac.ke",
        "phone_number": "0712345000",
        "faculty": "School of Information Science and Technology",
        "department": "Computing Sciences",
        "program": "BSc. Computer Science",
        "year_of_study": 3,
        "enrollment_status": "active",
        "is_eligible": True,
    },
    "PatchedMockStudentRecordRequest": {
        "enrollment_status": "active",
        "is_eligible": True,
    },
    "SmartSearchRequestRequest": {
        "query": "available books on python web api published since 2020",
        "limit": 5,
    },
    "AutoCategorizeRequestRequest": {
        "title": "Introduction to Deep Learning and Neural Networks",
        "description": "Machine learning algorithms, Python frameworks, and AI engineering.",
        "tags": ["machine-learning", "python"],
    },
    "ChatRequestRequest": {
        "message": "Recommend me a book on distributed databases",
    },
    "SendNotificationRequest": {
        "channel": "email",
        "notification_type": "due_reminder",
        "recipient_address": "brian.atambo@kisiiuniversity.ac.ke",
        "subject": "Library Book Due Reminder",
        "message": "Your borrowed book is due in 2 days. Please return or renew on time.",
    },
    "TriggerJobRequest": {
        "job": "all",
    },
}

ARRAY_JSON_FIELDS = {"tags", "scopes", "authors", "subjects", "allowed_grants", "referenced_books"}

HTTP_STATUS_DESCRIPTIONS = {
    "200": "Successful response.",
    "201": "Resource created successfully.",
    "204": "No content.",
    "400": "Bad request / validation error.",
    "401": "Authentication required or invalid credentials.",
    "403": "Permission denied.",
    "404": "Resource not found.",
    "409": "Business rule conflict.",
    "500": "Internal server error.",
    "502": "Upstream external service error.",
    "503": "Service unavailable.",
}


def _simplify_blank_oneof(prop_schema: dict) -> dict:
    """Flattens drf-spectacular's blank-string oneOf unions into a single Postman-friendly string schema."""
    one_of = prop_schema.get("oneOf")
    if not isinstance(one_of, list) or len(one_of) != 2:
        return prop_schema
    non_empty = [s for s in one_of if isinstance(s, dict) and s.get("maxLength") != 0]
    empty_alt = [s for s in one_of if isinstance(s, dict) and s.get("maxLength") == 0]
    if len(non_empty) == 1 and len(empty_alt) == 1:
        merged = deepcopy(non_empty[0])
        for k, v in prop_schema.items():
            if k != "oneOf" and k not in merged:
                merged[k] = v
        return merged
    return prop_schema


def _fix_untyped_json_fields(schema_obj: dict):
    props = schema_obj.get("properties")
    if not isinstance(props, dict):
        return
    for prop_name, prop_schema in list(props.items()):
        if prop_schema == {}:
            if prop_name in ARRAY_JSON_FIELDS:
                props[prop_name] = {"type": "array", "items": {"type": "string"}}
            else:
                props[prop_name] = {"type": "object"}
        elif isinstance(prop_schema, dict) and "oneOf" in prop_schema:
            props[prop_name] = _simplify_blank_oneof(prop_schema)


def postman_compat_postprocess_hook(result, generator, request, public):
    """Postprocesses OpenAPI 3.0.3 schema for seamless Postman import & zero placeholder 400s."""
    schemas = result.get("components", {}).get("schemas", {})

    # 1. Clean untyped JSON fields and attach realistic singular `example` to every request schema & its properties
    for name, schema_obj in schemas.items():
        if not isinstance(schema_obj, dict):
            continue
        _fix_untyped_json_fields(schema_obj)
        if name in REQUEST_SCHEMA_EXAMPLES:
            example_payload = deepcopy(REQUEST_SCHEMA_EXAMPLES[name])
            schema_obj["example"] = example_payload
            props = schema_obj.get("properties", {})
            for field_name, field_val in example_payload.items():
                if field_name in props and isinstance(props[field_name], dict):
                    # Avoid setting `example` on direct $ref nodes (OpenAPI 3.0 prefers siblings only on non-$ref)
                    if "$ref" not in props[field_name]:
                        props[field_name]["example"] = field_val

    # 2. Set top-level Bearer JWT security so Postman configures Collection Auth once
    #    and every protected request inherits it automatically (instead of overriding per-request
    #    or injecting placeholder X-API-Key headers).
    result["security"] = [{"jwtAuth": []}]

    # 3. Convert plural `examples` -> singular `example` on requestBody media types and path/query parameters
    #    and normalize per-operation security for clean Postman inheritance.
    for path_item in result.get("paths", {}).values():
        if not isinstance(path_item, dict):
            continue
        for method, operation in path_item.items():
            if not isinstance(operation, dict):
                continue

            op_security = operation.get("security")
            if isinstance(op_security, list):
                if {} in op_security:
                    # Public endpoint (AllowAny or public GET): explicitly No Auth in Postman
                    operation["security"] = []
                else:
                    # Protected endpoint: remove per-operation security so Postman uses "Inherit auth from parent"
                    operation.pop("security", None)

            # Responses: populate non-empty descriptions (required by Postman & Spectral OpenAPI linters)
            for status_code, resp_obj in operation.get("responses", {}).items():
                if isinstance(resp_obj, dict) and not resp_obj.get("description"):
                    resp_obj["description"] = HTTP_STATUS_DESCRIPTIONS.get(str(status_code), "API response.")

            # Parameters: ensure optional query params explicitly mark required=False and have sane pagination examples
            for param in operation.get("parameters", []):
                if param.get("in") == "query" and "required" not in param:
                    param["required"] = False
                if param.get("in") == "query" and param.get("name") == "page":
                    param["example"] = 1
                elif param.get("in") == "query" and param.get("name") == "page_size":
                    param["example"] = 20
                if "examples" in param and isinstance(param["examples"], dict) and param["examples"]:
                    first_ex = next(iter(param["examples"].values()))
                    if isinstance(first_ex, dict) and "value" in first_ex:
                        param["example"] = first_ex["value"]
                    del param["examples"]

            # RequestBody: ensure singular `example` exists on application/json
            req_body = operation.get("requestBody")
            if not isinstance(req_body, dict):
                continue
            content = req_body.get("content", {})
            app_json = content.get("application/json")
            if not isinstance(app_json, dict):
                continue

            if "examples" in app_json and isinstance(app_json["examples"], dict) and app_json["examples"]:
                first_ex = next(iter(app_json["examples"].values()))
                if isinstance(first_ex, dict) and "value" in first_ex:
                    app_json["example"] = deepcopy(first_ex["value"])
                del app_json["examples"]
            elif "example" not in app_json:
                ref = app_json.get("schema", {}).get("$ref", "")
                if ref.startswith("#/components/schemas/"):
                    ref_name = ref.split("/")[-1]
                    if ref_name in REQUEST_SCHEMA_EXAMPLES:
                        app_json["example"] = deepcopy(REQUEST_SCHEMA_EXAMPLES[ref_name])

    return result
