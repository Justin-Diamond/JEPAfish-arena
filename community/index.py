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
# Cheap burst protection within a warm Lambda worker. Cross-worker limits use
# conditional DynamoDB updates. Keep only short-lived keys, never raw IPs.
BURSTS = {}
BLOCKED = {}
VIEW_LIMIT = 100_000


def table():
    global TABLE
    if TABLE is None:
        import boto3
        from botocore.config import Config
        config = Config(connect_timeout=1, read_timeout=2, retries={"total_max_attempts": 1})
        TABLE = boto3.resource("dynamodb", config=config).Table(os.environ["TABLE_NAME"])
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


def throttle_key(path, source, bucket):
    secret = os.environ["ADMIN_DIGEST"].encode()
    return hmac.new(secret, f"{bucket}:{path}:{source}".encode(), hashlib.sha256).hexdigest()


def within_burst(path, ip, now):
    window = now // 60
    if BURSTS.get("minute") != window:
        BURSTS.clear()
        BURSTS["minute"] = window
    # Independent budgets keep traffic counting from taking over signups.
    worker, per_source = {"/view": (180, 20), "/join": (45, 8), "/admin": (24, 10)}[path]
    if BURSTS.get(path, 0) >= worker:
        return False
    key = throttle_key(path, ip, window)
    if BURSTS.get(key, 0) >= per_source:
        return False
    BURSTS[key] = BURSTS.get(key, 0) + 1
    BURSTS[path] = BURSTS.get(path, 0) + 1
    return True


def allowed(path, ip, now, limit):
    # A rotating keyed digest for abuse controls, separate from daily totals.
    # No raw IP address or identifier is written into a member or traffic row.
    bucket = now // 600
    key = throttle_key(path, ip, bucket)
    if BLOCKED.get("bucket") != bucket:
        quota_day = BLOCKED.get("day")
        BLOCKED.clear()
        BLOCKED["day"] = quota_day
        BLOCKED["bucket"] = bucket
    if key in BLOCKED:
        return False
    try:
        table().update_item(
            Key={"pk": "limit", "sk": key},
            UpdateExpression="SET expires = :ttl ADD hits :one",
            ConditionExpression="attribute_not_exists(hits) OR hits < :cap",
            ExpressionAttributeValues={":ttl": (bucket + 1) * 600, ":one": 1, ":cap": limit},
        )
        return True
    except table().meta.client.exceptions.ConditionalCheckFailedException:
        BLOCKED[key] = True
        return False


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
    if headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        return reply(415)
    body = event.get("body") or "{}"
    if len(body) > 4096:
        return reply(413)
    if path != "/join" and (body.strip() != "{}" or event.get("isBase64Encoded")):
        return reply(400)
    now = datetime.now(timezone.utc)
    ts = int(now.timestamp())
    if path == "/admin":
        digest = os.environ["ADMIN_DIGEST"]
        auth = headers.get("authorization", "")
        if not re.fullmatch(r"Bearer [ -~]{1,512}", auth) or not re.fullmatch("[a-f0-9]{32}:[a-f0-9]{64}", digest):
            return reply(401)
        if not (within_burst(path, http["sourceIp"], ts)
                and allowed(path, http["sourceIp"], ts, 30)
                and allowed(path, "*", ts, 120)):
            return reply(429)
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
        day = now.date().isoformat()
        if BLOCKED.get("day") == day or not within_burst(path, http["sourceIp"], ts):
            return reply(429)
        try:
            table().update_item(Key={"pk": "day", "sk": day},
                                UpdateExpression="ADD hits :one",
                                ConditionExpression="attribute_not_exists(hits) OR hits < :cap",
                                ExpressionAttributeValues={":one": 1, ":cap": VIEW_LIMIT})
        except table().meta.client.exceptions.ConditionalCheckFailedException:
            BLOCKED["day"] = day
            return reply(429)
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
    if not (within_burst(path, http["sourceIp"], ts)
            and allowed(path, http["sourceIp"], ts, 8)
            and allowed(path, "*", ts, 100)):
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
