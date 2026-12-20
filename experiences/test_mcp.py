import base64
import json

from django.test import TestCase

from .models import Experience, Phenomenon, Practice
from .tests import experience, member

MODERN = "2026-07-28"


class McpTests(TestCase):
    def setUp(self):
        author = member()
        self.public = experience(author, title="Test light", body="Test body with light.")
        self.public.phenomena.set([Phenomenon.named("Test light")])
        self.community = experience(
            author, Experience.Visibility.COMMUNITY, title="Test community light"
        )

    def modern(self, method, params=None, **headers):
        params = (params or {}) | {"_meta": {"io.modelcontextprotocol/protocolVersion": MODERN}}
        headers = {"MCP-Protocol-Version": MODERN, "Mcp-Method": method} | headers
        if method == "tools/call":
            headers.setdefault("Mcp-Name", params["name"])
        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        return self.client.post(
            "/mcp", json.dumps(body), content_type="application/json", headers=headers
        )

    def legacy(self, method, params=None):
        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
        return self.client.post("/mcp", json.dumps(body), content_type="application/json")

    def call(self, name, **arguments):
        return self.modern("tools/call", {"name": name, "arguments": arguments}).json()["result"]

    def test_discover_names_the_versions(self):
        result = self.modern("server/discover").json()["result"]
        self.assertEqual(result["supportedVersions"], [MODERN])
        self.assertIn("tools", result["capabilities"])

    def test_older_clients_can_initialize(self):
        result = self.legacy("initialize", {"protocolVersion": "2025-06-18"}).json()["result"]
        self.assertEqual(result["protocolVersion"], "2025-06-18")
        tools = self.legacy("tools/list").json()["result"]["tools"]
        self.assertEqual(len(tools), 3)

    def test_search_sees_only_public_experiences(self):
        found = self.call("search_experiences", query="light")["structuredContent"]
        self.assertEqual([e["title"] for e in found["experiences"]], ["Test light"])
        self.assertTrue(found["experiences"][0]["url"].startswith("http"))

    def test_search_narrows_by_phenomenon_and_practice(self):
        self.public.practice = Practice.named("Test sitting")
        self.public.save()
        experience(member("other"), title="Test other")

        def titles(**arguments):
            found = self.call("search_experiences", **arguments)["structuredContent"]
            return [e["title"] for e in found["experiences"]]

        self.assertEqual(titles(), ["Test other", "Test light"])
        self.assertEqual(titles(phenomenon="test-light"), ["Test light"])
        self.assertEqual(titles(practice="test-sitting"), ["Test light"])
        self.assertEqual(titles(practice="test-nothing"), [])

    def test_a_public_experience_is_read_in_full_with_its_public_answers(self):
        reader = member("reader")
        self.public.body = "Test body. " * 40
        self.public.save()
        experience(reader, in_response_to=self.public, title="Test public answer")
        experience(
            reader,
            Experience.Visibility.COMMUNITY,
            in_response_to=self.public,
            title="Test community answer",
        )
        result = self.call("get_experience", id=self.public.pk)
        read = result["structuredContent"]
        self.assertEqual(read["text"], self.public.body)
        self.assertTrue(read["excerpt"].endswith("…"))
        self.assertEqual([a["title"] for a in read["answers"]], ["Test public answer"])
        self.assertIn(self.public.body, result["content"][0]["text"])
        self.assertNotIn("Test community answer", json.dumps(result))

    def test_community_experience_cannot_be_read(self):
        result = self.call("get_experience", id=self.community.pk)
        self.assertTrue(result["isError"])
        self.assertNotIn("Test community light", json.dumps(result))

    def test_topics_count_public_experiences(self):
        topics = self.call("list_topics")["structuredContent"]
        self.assertEqual(
            topics["phenomena"], [{"slug": "test-light", "name": "Test light", "count": 1}]
        )

    def test_wrong_arguments_are_explained_to_the_model(self):
        wrong = [
            ("search_experiences", {"limit": "many"}, "limit must be"),
            ("search_experiences", {"limit": 21}, "limit must be between 1 and 20"),
            ("search_experiences", {"color": "red"}, "Unknown arguments: color"),
            ("get_experience", {}, "Missing arguments: id"),
        ]
        for tool, arguments, explanation in wrong:
            with self.subTest(explanation):
                result = self.call(tool, **arguments)
                self.assertTrue(result["isError"])
                self.assertIn(explanation, result["content"][0]["text"])

    def test_malformed_requests_get_the_right_error(self):
        def ask(method, params=None):
            return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}

        wrong = [
            ("not json", 400, -32700),
            (["a", "list"], 400, -32600),
            ({"id": 1}, 400, -32600),
            (ask("ping", ["a", "list"]), 400, -32602),
            (ask("ping", {"_meta": "text"}), 400, -32602),
            (ask("test/nothing"), 200, -32601),
            (ask("tools/call", {"name": "test_nothing"}), 200, -32602),
            (ask("tools/call", {"name": "list_topics", "arguments": "text"}), 200, -32602),
        ]
        for message, status, code in wrong:
            with self.subTest(message):
                body = message if isinstance(message, str) else json.dumps(message)
                response = self.client.post("/mcp", body, content_type="application/json")
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json()["error"]["code"], code)

    def test_tool_name_header_may_be_base64(self):
        params = {"name": "list_topics"}
        encoded = base64.b64encode(b"list_topics").decode()
        for header, status in ((f"=?base64?{encoded}?=", 200), ("=?base64?broken?=", 400)):
            with self.subTest(header):
                response = self.modern("tools/call", params, **{"Mcp-Name": header})
                self.assertEqual(response.status_code, status)

    def test_headers_must_match_the_body(self):
        response = self.modern("tools/list", **{"Mcp-Method": "tools/call"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], -32020)

    def test_unknown_version_lists_supported_ones(self):
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/list",
            "params": {"_meta": {"io.modelcontextprotocol/protocolVersion": "1900-01-01"}},
        }
        response = self.client.post(
            "/mcp",
            json.dumps(body),
            content_type="application/json",
            headers={"MCP-Protocol-Version": "1900-01-01", "Mcp-Method": "tools/list"},
        )
        self.assertEqual(response.json()["error"]["data"]["supported"], [MODERN])

    def test_notifications_are_accepted_and_get_is_not(self):
        body = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        response = self.client.post("/mcp", json.dumps(body), content_type="application/json")
        self.assertEqual(response.status_code, 202)
        self.assertEqual(self.client.get("/mcp").status_code, 405)

    def test_foreign_origin_is_refused(self):
        response = self.client.post(
            "/mcp",
            "{}",
            content_type="application/json",
            headers={"Origin": "https://evil.example"},
        )
        self.assertEqual(response.status_code, 403)
