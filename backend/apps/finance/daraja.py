import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from django.conf import settings


class DarajaError(Exception):
    def __init__(self, message, may_have_succeeded=False):
        super().__init__(message)
        self.may_have_succeeded = may_have_succeeded


def payment_mode():
    mode = os.getenv("DWP_PAYMENT_MODE", "daraja").strip().lower()
    if mode not in {"daraja", "mock"}:
        raise DarajaError("DWP_PAYMENT_MODE must be daraja or mock.")
    if mode == "mock" and not settings.DEBUG:
        raise DarajaError("Mock payments are available only in local development with DJANGO_DEBUG=1.")
    return mode


def normalize_msisdn(value):
    digits = re.sub(r"\D", "", str(value or ""))
    if digits.startswith("0") and len(digits) == 10:
        digits = "254" + digits[1:]
    elif digits.startswith("2540"):
        digits = "254" + digits[4:]
    if len(digits) != 12 or not digits.startswith("254") or digits[3] not in "17":
        raise ValueError("Enter a Kenyan M-Pesa number such as 0712345678 or +254712345678.")
    return digits


def _config():
    environment = os.getenv("DARAJA_ENVIRONMENT", "sandbox").lower()
    if environment not in {"sandbox", "production"}:
        raise DarajaError("DARAJA_ENVIRONMENT must be sandbox or production.")
    base = "https://sandbox.safaricom.co.ke" if environment == "sandbox" else "https://api.safaricom.co.ke"
    required = ["DARAJA_CONSUMER_KEY", "DARAJA_CONSUMER_SECRET", "DARAJA_SHORTCODE", "DARAJA_PASSKEY", "DARAJA_B2C_SHORTCODE", "DARAJA_INITIATOR_NAME", "DARAJA_SECURITY_CREDENTIAL", "DARAJA_CALLBACK_TOKEN", "DARAJA_PUBLIC_BASE_URL"]
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise DarajaError("M-Pesa is not configured. Set: " + ", ".join(missing))
    callback_base = os.getenv("DARAJA_PUBLIC_BASE_URL", "").rstrip("/")
    if not callback_base.startswith("https://"):
        raise DarajaError("DARAJA_PUBLIC_BASE_URL must be a public HTTPS URL.")
    callback_token = urllib.parse.quote(os.environ["DARAJA_CALLBACK_TOKEN"], safe="")
    callback = f"{callback_base}/api/v1/payments/daraja/callback/{callback_token}"
    return base, callback


def _request(url, payload=None, headers=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers or {}, method="GET" if payload is None else "POST")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            body = response.read().decode("utf-8")
            result = json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise DarajaError(f"Daraja returned HTTP {exc.code}: {body[:500]}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise DarajaError("Could not confirm Daraja's response. The provider may have received the request; reconcile before retrying.", may_have_succeeded=True) from exc
    if isinstance(result, dict) and result.get("errorCode"):
        raise DarajaError(result.get("errorMessage", "Daraja rejected the request."))
    return result


def _access_token(base):
    key = os.environ["DARAJA_CONSUMER_KEY"]
    secret = os.environ["DARAJA_CONSUMER_SECRET"]
    encoded = base64.b64encode(f"{key}:{secret}".encode()).decode()
    url = f"{base}/oauth/v1/generate?grant_type=client_credentials"
    response = _request(url, headers={"Authorization": f"Basic {encoded}"})
    token = response.get("access_token")
    if not token:
        raise DarajaError("Daraja did not return an access token.")
    return token


def _post_json(base, path, payload):
    return _request(f"{base}{path}", payload=payload, headers={"Authorization": f"Bearer {_access_token(base)}", "Content-Type": "application/json"})


def stk_push(phone, amount_minor, listing_id):
    base, callback = _config()
    phone = normalize_msisdn(phone)
    if amount_minor <= 0 or amount_minor % 100:
        raise DarajaError("M-Pesa funding must be a positive whole-KES amount.")
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    shortcode = os.environ["DARAJA_SHORTCODE"]
    password = base64.b64encode(f"{shortcode}{os.environ['DARAJA_PASSKEY']}{timestamp}".encode()).decode()
    return _post_json(base, "/mpesa/stkpush/v1/processrequest", {
        "BusinessShortCode": shortcode,
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": os.getenv("DARAJA_STK_TRANSACTION_TYPE", "CustomerPayBillOnline"),
        "Amount": amount_minor // 100,
        "PartyA": phone,
        "PartyB": shortcode,
        "PhoneNumber": phone,
        "CallBackURL": f"{callback}/stk/",
        "AccountReference": f"DWP-{listing_id}",
        "TransactionDesc": f"DWP work budget {listing_id}",
    })


def b2c_payment(phone, amount_minor, reference, purpose):
    base, callback = _config()
    phone = normalize_msisdn(phone)
    if amount_minor <= 0 or amount_minor % 100:
        raise DarajaError("M-Pesa disbursements must be a positive whole-KES amount.")
    payload = _post_json(base, "/mpesa/b2c/v3/paymentrequest", {
        "OriginatorConversationID": reference,
        "InitiatorName": os.environ["DARAJA_INITIATOR_NAME"],
        "SecurityCredential": os.environ["DARAJA_SECURITY_CREDENTIAL"],
        "CommandID": os.getenv("DARAJA_B2C_COMMAND_ID", "BusinessPayment"),
        "Amount": amount_minor // 100,
        "PartyA": os.environ["DARAJA_B2C_SHORTCODE"],
        "PartyB": phone,
        "Remarks": f"DWP {purpose}"[:100],
        "QueueTimeOutURL": f"{callback}/b2c-timeout/",
        "ResultURL": f"{callback}/b2c-result/",
        "Occasion": reference[:100],
    })
    if payload.get("ResponseCode") not in (None, "0"):
        raise DarajaError(payload.get("ResponseDescription", "Daraja rejected the B2C request."))
    conversation_id = payload.get("ConversationID") or payload.get("OriginatorConversationID")
    if not conversation_id:
        raise DarajaError("Daraja did not return a conversation ID; reconcile before retrying.")
    return payload, conversation_id
