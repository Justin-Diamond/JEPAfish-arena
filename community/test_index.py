"""Offline tests for the public signup and private owner API.

Run with python -m unittest community.test_index. All records are synthetic.
"""
import base64
import hashlib
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

if __package__:
    from . import index as api
else:
    import index as api


NOW = datetime(2026, 3, 5, 23, 59, tzinfo=timezone.utc)
IP = "192.0.2.5"
TOKEN = "synthetic-owner-test"
TEST_SALT = bytes(range(16))
TEST_VERIFIER = TEST_SALT.hex() + ":" + hashlib.pbkdf2_hmac(
    "sha256", TOKEN.encode(), TEST_SALT, 600_000).hex()
MEMBER = {"name": "Taylor", "email": "Taylor@example.invalid", "consent": True}


class AlreadyExists(Exception):
    pass


class CommunityAPI(unittest.TestCase):
    def setUp(self):
        api.BURSTS.clear()
        api.BLOCKED.clear()
        self.db = Mock()
        self.db.meta.client.exceptions.ConditionalCheckFailedException = AlreadyExists
        self.db.update_item.return_value = {"Attributes": {"hits": 1}}
        self.db.query.return_value = {"Items": []}
        for replacement in (
            patch.object(api, "TABLE", self.db),
            patch.object(api, "datetime"),
            patch.dict(api.os.environ, {"ADMIN_DIGEST": TEST_VERIFIER}, clear=True),
        ):
            replacement.start()
            self.addCleanup(replacement.stop)
        api.datetime.now.return_value = NOW

    def call(self, path, status, *, data=None, auth="", origin="https://jepafish.com",
             method="POST", content="application/json", raw=None, encoded=False):
        event = {
            "requestContext": {"http": {"method": method, "sourceIp": IP}},
            "headers": {"content-type": content, "origin": origin, "authorization": auth},
            "rawPath": path,
            "body": raw if raw is not None else json.dumps(data if data is not None else {}),
            "isBase64Encoded": encoded,
        }
        response = api.handler(event, None)
        self.assertEqual(response["statusCode"], status)
        headers = response["headers"]
        self.assertEqual(headers["Access-Control-Allow-Origin"], "https://jepafish.com")
        self.assertEqual(headers["Cache-Control"], "private, no-store")
        self.assertNotIn(TOKEN, str(response))
        self.assertNotIn(IP, str(response))
        return json.loads(response["body"]) if response["body"] else None

    def test_request_boundaries_before_storage(self):
        for path in ("/join", "/view", "/admin"):
            self.call(path, 403, origin="https://example.invalid")
            self.call(path, 403, origin="")
            self.call(path, 204, method="OPTIONS")
            self.call(path, 405, method="GET")
            self.call(path, 415, content="text/plain")
            self.call(path, 413, raw="x" * 4097)
        self.call("/members", 404)
        self.assertEqual(self.db.method_calls, [])

    def test_admin_denies_unauthenticated_reads(self):
        for auth in ("", "Basic " + TOKEN, "Bearer wrong", "Bearer " + TEST_VERIFIER):
            self.assertIsNone(self.call("/admin", 401, auth=auth))
        for invalid in ("", hashlib.sha256(TOKEN.encode()).hexdigest(), "0" * 32 + ":invalid"):
            with patch.dict(api.os.environ, {"ADMIN_DIGEST": invalid}):
                self.assertIsNone(self.call("/admin", 401, auth="Bearer " + TOKEN))
        self.db.query.assert_not_called()

    def test_consent_contact_and_input_validation(self):
        for data in (
            {"consent": True, "name": "Taylor"}, {"email": MEMBER["email"]},
            {**MEMBER, "consent": 1}, {**MEMBER, "consent": False}, {**MEMBER, "name": []},
            {**MEMBER, "email": "   "}, {**MEMBER, "email": "oops@"},
            {**MEMBER, "phone": "1234"}, {**MEMBER, "phone": "+1-555-ABCD"},
            {**MEMBER, "name": "x" * 81}, {**MEMBER, "name": "one\ntwo"},
            {**MEMBER, "email": "a" * 250 + "@example.invalid"}, [],
        ):
            with self.subTest(data=data):
                self.assertIsNone(self.call("/join", 400, data=data))
        self.call("/join", 400, raw="{")
        self.call("/join", 400, raw="not-base64", encoded=True)
        self.assertEqual(self.call("/join", 200, data={**MEMBER, "website": "bot"}), {"ok": True})
        self.assertEqual(self.db.method_calls, [])

    def test_phone_cannot_replace_a_valid_email(self):
        data = {"consent": True, "phone": "+1 (202) 555-0100"}
        self.call("/join", 400, data=data)
        for email in (None, "", "  ", "oops", "one@@example.invalid", "taylor@example",
                      "taylor@.example.invalid", "two names@example.invalid"):
            with self.subTest(email=email):
                self.call("/join", 400, data={**data, "email": email})
        self.assertEqual(self.db.method_calls, [])

    def test_email_duplicates_have_same_reply_and_cannot_overwrite_optional_details(self):
        stored = {}

        def insert(Item, ConditionExpression):
            if ConditionExpression == "attribute_not_exists(pk)" and Item["sk"] in stored:
                raise AlreadyExists
            stored[Item["sk"]] = Item

        self.db.put_item.side_effect = insert
        for data in (
            MEMBER, {**MEMBER, "email": " taylor@EXAMPLE.invalid ", "name": "Replacement",
                     "phone": "12025550100"},
            {"email": " second+chess@example.invalid ", "phone": "+1 (202) 555-0100", "consent": True},
            {"email": "SECOND+chess@example.invalid", "phone": "12025550101", "consent": True},
        ):
            raw = base64.b64encode(json.dumps(data).encode()).decode()
            self.assertEqual(self.call("/join", 200, raw=raw, encoded=True), {"ok": True})
        self.assertEqual(len(stored), 2)
        self.assertEqual([row["name"] for row in stored.values()], ["Taylor", ""])
        self.assertEqual([row["email"] for row in stored.values()], [MEMBER["email"], "second+chess@example.invalid"])
        self.assertEqual([row["phone"] for row in stored.values()], ["", "+1 (202) 555-0100"])
        self.assertIn(hashlib.sha256(b"email:taylor@example.invalid").hexdigest(), stored)
        for row in stored.values():
            self.assertEqual(row["pk"], "member")
            self.assertEqual(row["consent"], "jepafish-updates-v1")
            self.assertEqual(row["joinedAt"], NOW.isoformat())
            self.assertNotIn(IP, str(row))

    def test_page_loads_store_only_utc_day_and_atomic_increment(self):
        for delta in (0, 2):
            instant = NOW + timedelta(minutes=delta)
            api.datetime.now.return_value = instant
            self.assertIsNone(self.call("/view", 204))
            self.db.update_item.assert_called_with(
                Key={"pk": "day", "sk": instant.date().isoformat()},
                UpdateExpression="ADD hits :one", ExpressionAttributeValues={":one": 1, ":cap": api.VIEW_LIMIT},
                ConditionExpression="attribute_not_exists(hits) OR hits < :cap",
            )
        self.assertEqual(self.db.update_item.call_count, 2)
        self.db.query.assert_not_called()
        self.db.put_item.assert_not_called()

    def test_admin_reads_all_pages_but_excludes_internal_fields(self):
        item = api.member(MEMBER, NOW)
        legacy = {"pk": "member", "sk": "legacy-phone-only", "name": "", "email": "",
                  "phone": "+1 (202) 555-0100", "joinedAt": NOW.isoformat()}
        cursor = {"pk": "member", "sk": item["sk"]}
        self.db.query.side_effect = [
            {"Items": [item], "LastEvaluatedKey": cursor}, {"Items": [legacy]},
            {"Items": [{"sk": "2026-03-04", "hits": 3}, {"sk": "2026-03-05", "hits": 8}]},
        ]
        self.assertEqual(self.call("/admin", 200, auth="Bearer " + TOKEN), {
            "members": [{"name": "Taylor", "email": MEMBER["email"], "phone": "",
                         "joinedAt": NOW.isoformat()},
                        {"name": "", "email": "", "phone": legacy["phone"], "joinedAt": NOW.isoformat()}],
            "days": [{"date": "2026-03-04", "views": 3}, {"date": "2026-03-05", "views": 8}],
            "totalViews": 11,
        })
        pages = self.db.query.call_args_list
        self.assertEqual(pages[1].kwargs["ExclusiveStartKey"], cursor)
        self.assertEqual([p.kwargs["ExpressionAttributeValues"][":pk"] for p in pages],
                         ["member", "member", "day"])

    def test_abuse_limits_hide_records_and_use_temporary_keys(self):
        for path, hits in (("/join", 9), ("/admin", 31)):
            self.db.update_item.side_effect = AlreadyExists
            self.assertIsNone(self.call(path, 429, auth="Bearer " + TOKEN, data=MEMBER if path=="/join" else {}))
            update = self.db.update_item.call_args.kwargs
            self.assertEqual(update["ExpressionAttributeValues"][":cap"], hits - 1)
            self.assertNotIn(IP, str(update))
            self.assertEqual(update["Key"]["pk"], "limit")
            self.assertGreater(update["ExpressionAttributeValues"][":ttl"], NOW.timestamp())
        self.db.query.assert_not_called()
        self.db.put_item.assert_not_called()

    def test_no_storage_for_invalid_counter_or_admin_payload(self):
        self.call("/view", 400, data=MEMBER)
        self.call("/admin", 401, auth="Bearer " + "x" * 513)
        self.call("/admin", 401)
        self.assertEqual(self.db.method_calls, [])

    def test_view_burst_resets_and_does_not_block_signups(self):
        for _ in range(20):
            self.call("/view", 204)
        self.call("/view", 429)
        self.assertEqual(self.db.update_item.call_count, 20)
        self.assertNotIn(IP, str(api.BURSTS))
        self.call("/join", 200, data=MEMBER)
        api.datetime.now.return_value = NOW + timedelta(minutes=1)
        self.call("/view", 204)

    def test_global_limits_stop_expensive_work_and_cache_denial(self):
        for path in ("/join", "/admin"):
            self.db.update_item.reset_mock()
            self.db.update_item.side_effect = [None, AlreadyExists, None]
            with patch.object(api.hashlib, "pbkdf2_hmac") as verify:
                for _ in range(2):
                    self.call(path, 429, auth="Bearer " + TOKEN,
                              data=MEMBER if path == "/join" else {})
                verify.assert_not_called()
            self.assertEqual(self.db.update_item.call_count, 3)
        self.db.put_item.assert_not_called()
        self.db.query.assert_not_called()

    def test_daily_counter_cap_recovers_at_midnight(self):
        self.db.update_item.side_effect = [AlreadyExists, None]
        self.call("/view", 429)
        self.call("/view", 429)
        self.assertEqual(self.db.update_item.call_count, 1)
        api.datetime.now.return_value = NOW + timedelta(minutes=2)
        self.call("/view", 204)

    def test_storage_errors_do_not_expose_details(self):
        self.db.query.side_effect = RuntimeError(MEMBER["email"])
        self.assertEqual(self.call("/admin", 503, auth="Bearer " + TOKEN), {"error": "Unavailable"})


if __name__ == "__main__":
    unittest.main()
