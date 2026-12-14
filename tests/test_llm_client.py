"""Contract tests for hosted Llama 3.3 inference."""
import unittest
from unittest.mock import Mock, patch

import requests
from a_jent.llm_client import LlamaClient, LLMError


class TestLlamaClient(unittest.TestCase):
    def setUp(self):
        self.client = LlamaClient()
        self.client.base_url = "https://api.example.test/v1"
        self.client.api_key = "test-secret"
        self.client.model = "llama-3.3-70b-versatile"

    @patch("a_jent.llm_client.requests.post")
    def test_chat_uses_openai_compatible_contract(self, post):
        response = Mock()
        response.json.return_value = {"choices": [{"message": {"content": "  Hello from Llama  "}}]}
        post.return_value = response
        answer = self.client.chat([{"role": "user", "content": "Hello"}])
        self.assertEqual(answer, "Hello from Llama")
        args, kwargs = post.call_args
        self.assertEqual(args[0], "https://api.example.test/v1/chat/completions")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-secret")
        self.assertEqual(kwargs["json"]["model"], "llama-3.3-70b-versatile")

    @patch("a_jent.llm_client.requests.post")
    def test_full_endpoint_is_not_duplicated(self, post):
        self.client.base_url += "/chat/completions"
        response = Mock()
        response.json.return_value = {"choices": [{"message": {"content": "ok"}}]}
        post.return_value = response
        self.client.chat([{"role": "user", "content": "Hi"}])
        self.assertEqual(post.call_args.args[0], self.client.base_url)

    def test_missing_credentials_fail_closed(self):
        self.client.api_key = ""
        with self.assertRaisesRegex(LLMError, "not configured"):
            self.client.chat([{"role": "user", "content": "Hi"}])

    def test_remote_http_endpoint_is_rejected(self):
        self.client.base_url = "http://provider.example/v1"
        with self.assertRaisesRegex(LLMError, "HTTPS"):
            self.client.chat([{"role": "user", "content": "Hi"}])

    def test_invalid_messages_are_rejected(self):
        with self.assertRaisesRegex(LLMError, "valid roles"):
            self.client.chat([{"role": "tool", "content": "execute"}])

    @patch("a_jent.llm_client.requests.post")
    def test_provider_http_error_does_not_expose_body_or_secret(self, post):
        response = Mock()
        response.status_code = 401
        response.raise_for_status.side_effect = requests.HTTPError(response=response)
        post.return_value = response
        with self.assertRaisesRegex(LLMError, "HTTP 401") as caught:
            self.client.chat([{"role": "user", "content": "Hi"}])
        self.assertNotIn("test-secret", str(caught.exception))

    @patch("a_jent.llm_client.requests.post")
    def test_malformed_completion_is_rejected(self, post):
        response = Mock()
        response.json.return_value = {"choices": []}
        post.return_value = response
        with self.assertRaisesRegex(LLMError, "did not contain"):
            self.client.chat([{"role": "user", "content": "Hi"}])


if __name__ == "__main__":
    unittest.main()



    def test_base_url_with_embedded_credentials_is_rejected(self):
        self.client.base_url = "https://user:password@provider.example/v1"
        with self.assertRaisesRegex(LLMError, "without embedded credentials"):
            self.client.chat([{"role": "user", "content": "Hi"}])

    def test_base_url_with_query_string_is_rejected(self):
        self.client.base_url = "https://provider.example/v1?token=secret"
        with self.assertRaisesRegex(LLMError, "without embedded credentials"):
            self.client.chat([{"role": "user", "content": "Hi"}])
