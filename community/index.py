"""JEPAfish app API. Do not log events, member data, headers or request bodies."""
import base64
import hashlib
import hmac
import json
import os
import re
from datetime import datetime, timezone

ORIGIN = "https://jepafish.com"
TABLE = None


def table():
    global TABLE
    if TABLE is None:
        import boto3
        TABLE = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    return TABLE


def reply(status, data=None):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Access-Control-Allow-Origin": ORIGIN,
            "Access-Control-Allow-Headers": "Content-Type, Authorization",
            "Access-Control-Allow-Methods": "POST, OPTIONS",
            "Access-Control-Max-Age": "600",
            "Vary": "Origin",
        },
        "body": "" if data is None else json.dumps(data, separators=(",", ":")),
    }


def allowed(path, ip, now, limit):
    # A rotating keyed digest for abuse controls, separate from daily totals.
    # No raw IP address or identifier is written into a member or traffic row.
    bucket = now // 600
    secret = os.environ["ADMIN_DIGEST"].encode()
    key = hmac.new(secret, f"{bucket}:{path}:{ip}".encode(), hashlib.sha256).hexdigest()
    row = table().update_item(
        Key={"pk": "limit", "sk": key},
        UpdateExpression="SET expires = :ttl ADD hits :one",
        ExpressionAttributeValues={":ttl": (bucket + 1) * 600, ":one": 1},
        ReturnValues="UPDATED_NEW",
    )
    return row["Attributes"]["hits"] <= limit


def member(data, now):
    if data.get("consent") is not True:
        return None
    item = {}
    for field, length in (("name", 80), ("email", 254), ("phone", 32)):
        value = data.get(field, "")
        if not isinstance(value, str) or len(value) > length:
            return None
        if any(not ch.isprintable() and not ch.isspace() for ch in value) or any(ch in value for ch in "\r\n\t"):
            return None
        item[field] = value.strip()
    email, phone = item["email"], item["phone"]
    if not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", email):
        return None
    digits = re.sub("[^0-9]", "", phone)
    if phone and (not re.fullmatch(r"\+?[0-9(). -]+", phone) or not 7 <= len(digits) <= 15):
        return None
    identity = "email:" + email.casefold()
    item.update(pk="member", sk=hashlib.sha256(identity.encode()).hexdigest(),
                joinedAt=now.isoformat(), consent="jepafish-updates-v1")
    return item


def rows(partition):
    args = dict(KeyConditionExpression="pk = :pk", ExpressionAttributeValues={":pk": partition},
                ConsistentRead=True)
    while True:
        result = table().query(**args)
        yield from result["Items"]
        if "LastEvaluatedKey" not in result:
            return
        args["ExclusiveStartKey"] = result["LastEvaluatedKey"]


def dispatch(event):
    http = event["requestContext"]["http"]
    headers = event.get("headers", {})
    path = event.get("rawPath", "")
    if headers.get("origin") != ORIGIN:
        return reply(403)
    if path not in ("/view", "/join", "/admin"):
        return reply(404)
    if http["method"] == "OPTIONS":
        return reply(204)
    if http["method"] != "POST":
        return reply(405)
    if headers.get("content-type", "").split(";")[0].lower() != "application/json":
        return reply(415)
    body = event.get("body") or "{}"
    if len(body) > 4096:
        return reply(413)
    now = datetime.now(timezone.utc)
    if path == "/admin":
        digest = os.environ["ADMIN_DIGEST"]
        auth = headers.get("authorization", "")
        if not allowed(path, http["sourceIp"], int(now.timestamp()), 30):
            return reply(429)
        if not auth.startswith("Bearer ") or not re.fullmatch("[a-f0-9]{32}:[a-f0-9]{64}", digest):
            return reply(401)
        salt, expected = digest.split(":")
        candidate = hashlib.pbkdf2_hmac("sha256", auth[7:].encode(), bytes.fromhex(salt), 600_000)
        if not hmac.compare_digest(candidate, bytes.fromhex(expected)):
            return reply(401)
        members = [{key: row[key] for key in ("name", "email", "phone", "joinedAt")}
                   for row in rows("member")]
        days = [{"date": row["sk"], "views": int(row["hits"])} for row in rows("day")]
        return reply(200, {"members": members, "days": days,
                           "totalViews": sum(day["views"] for day in days)})
    if path == "/view":
        table().update_item(Key={"pk": "day", "sk": now.date().isoformat()},
                            UpdateExpression="ADD hits :one",
                            ExpressionAttributeValues={":one": 1})
        return reply(204)
    try:
        data = json.loads(base64.b64decode(body, validate=True) if event.get("isBase64Encoded") else body)
    except (ValueError, RecursionError):
        return reply(400)
    if not isinstance(data, dict):
        return reply(400)
    if data.get("website"):
        return reply(200, {"ok": True})
    row = member(data, now)
    if row is None:
        return reply(400)
    if not allowed(path, http["sourceIp"], int(now.timestamp()), 8):
        return reply(429)
    try:
        table().put_item(Item=row, ConditionExpression="attribute_not_exists(pk)")
    except table().meta.client.exceptions.ConditionalCheckFailedException:
        # Same response for duplicates. A stranger cannot edit an existing row.
        pass
    return reply(200, {"ok": True})


def handler(event, context):
    try:
        return dispatch(event)
    except Exception:
        return reply(503, {"error": "Unavailable"})
