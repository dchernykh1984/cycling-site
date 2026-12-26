"""The call to the model: what is asked, and what a failure becomes. The provider is never reached."""

import io
import json
import threading
import time
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from django.test import SimpleTestCase, override_settings

from agent.config import DEFAULT_LLM_MODEL
from assistant import llm

KEY = "sk-test-key"


def _reply(content, usage=None, finish_reason="stop"):
    body = {"choices": [{"message": {"content": content}, "finish_reason": finish_reason}], "usage": usage or {}}
    response = mock.MagicMock()
    response.read1.side_effect = [json.dumps(body).encode(), b""]
    response.__enter__.return_value = response
    return response


def _http_error(code):
    return urllib.error.HTTPError("https://example.test", code, "error", {}, io.BytesIO(b""))


@override_settings(ASSISTANT_LLM_API_KEY=KEY, ASSISTANT_LLM_BASE_URL="https://llm.example.test/")
class CompleteTests(SimpleTestCase):
    def test_the_request_asks_for_json_without_thinking(self):
        with mock.patch("urllib.request.urlopen", return_value=_reply('{"reply": "Hi"}')) as urlopen:
            self.assertEqual(llm.complete([{"role": "user", "content": "Hello"}]), {"reply": "Hi"})
        request = urlopen.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(request.full_url, "https://llm.example.test/chat/completions")
        self.assertEqual(request.get_header("Authorization"), f"Bearer {KEY}")
        self.assertEqual(payload["model"], DEFAULT_LLM_MODEL)
        self.assertEqual(payload["thinking"], {"type": "disabled"})
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertEqual(payload["messages"], [{"role": "user", "content": "Hello"}])

    def test_the_model_thinks_first_when_asked_to(self):
        with mock.patch("urllib.request.urlopen", return_value=_reply('{"reply": "Hi"}')) as urlopen:
            llm.complete([], think=True)
        self.assertEqual(json.loads(urlopen.call_args.args[0].data)["thinking"], {"type": "enabled"})

    @override_settings(ASSISTANT_LLM_API_KEY="")
    def test_without_a_key_nothing_is_sent(self):
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(llm.UnavailableError) as caught:
                llm.complete([])
        self.assertEqual(caught.exception.reason, llm.UnavailableError.NO_KEY)
        urlopen.assert_not_called()

    def test_silence_after_an_empty_line_is_not_waited_for_past_the_time_given(self):
        """A real answer, on a real connection: the empty line does not start the connection's timeout again."""

        class Quiet(BaseHTTPRequestHandler):
            def do_POST(self):
                self.send_response(200)
                self.send_header("Content-Length", "100")
                self.end_headers()
                time.sleep(0.8)
                self.wfile.write(b"\n")
                self.wfile.flush()
                done.wait(10)

            def log_message(self, *args):
                pass

        done = threading.Event()
        server = HTTPServer(("127.0.0.1", 0), Quiet)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(done.set)
        started = time.monotonic()
        with (
            override_settings(ASSISTANT_LLM_BASE_URL=f"http://127.0.0.1:{server.server_port}"),
            self.assertRaises(llm.UnavailableError) as caught,
        ):
            llm.complete([], timeout=1)
        self.assertEqual(caught.exception.reason, llm.UnavailableError.BUSY)
        self.assertLess(time.monotonic() - started, 1.6)  # not 0.8 + 1

    def test_a_provider_that_only_keeps_the_line_open_is_not_waited_for_past_the_time_given(self):
        response = mock.MagicMock()
        response.read1.return_value = b"\n"
        response.__enter__.return_value = response
        with (
            mock.patch("urllib.request.urlopen", return_value=response),
            mock.patch(
                "assistant.llm.time.monotonic", side_effect=[0, *[second for second in range(1, 5) for _ in "ab"]]
            ),
            self.assertRaises(llm.UnavailableError) as caught,
        ):
            llm.complete([], timeout=3)
        self.assertEqual((caught.exception.reason, response.read1.call_count), (llm.UnavailableError.BUSY, 4))

    def test_each_refusal_says_what_can_be_done(self):
        for code, reason in (
            (402, llm.UnavailableError.NO_BALANCE),
            (401, llm.UnavailableError.KEY_REFUSED),
            (429, llm.UnavailableError.BUSY),
            (503, llm.UnavailableError.BUSY),
        ):
            with self.subTest(code=code), mock.patch("urllib.request.urlopen", side_effect=_http_error(code)):
                with self.assertRaises(llm.UnavailableError) as caught:
                    llm.complete([])
                self.assertEqual(caught.exception.reason, reason)

    def test_no_connection_or_no_answer_in_time_is_busy(self):
        for error in (urllib.error.URLError("refused"), TimeoutError(), ConnectionResetError()):
            with self.subTest(error=type(error).__name__), mock.patch("urllib.request.urlopen", side_effect=error):
                with self.assertRaises(llm.UnavailableError) as caught:
                    llm.complete([])
                self.assertEqual(caught.exception.reason, llm.UnavailableError.BUSY)

    def test_an_answer_that_is_not_a_json_object_is_refused(self):
        for content in ("not json", "[1, 2]", None, ""):
            with self.subTest(content=content), mock.patch("urllib.request.urlopen", return_value=_reply(content)):
                with self.assertRaises(llm.UnavailableError) as caught:
                    llm.complete([])
                self.assertEqual(caught.exception.reason, llm.UnavailableError.BAD_ANSWER)

    def test_a_failure_says_whether_an_answer_may_have_been_written(self):
        """What a request turned down cost is nothing, and Training's limits do not count it (#762)."""
        cases: list[tuple[dict, bool]] = [
            ({"side_effect": _http_error(400)}, False),
            ({"side_effect": urllib.error.URLError("refused")}, False),
            ({"side_effect": TimeoutError()}, True),
            ({"return_value": _reply("not json")}, True),
            ({"return_value": _reply("{}", finish_reason="length")}, True),
        ]
        for reply, spent in cases:
            with self.subTest(reply=str(reply)[:60]), mock.patch("urllib.request.urlopen", **reply):
                with self.assertRaises(llm.UnavailableError) as caught:
                    llm.complete([])
                self.assertIs(caught.exception.spent, spent)

    def test_an_answer_may_be_held_shorter(self):
        with mock.patch("urllib.request.urlopen", return_value=_reply("{}")) as urlopen:
            llm.complete([], max_tokens=300)
        self.assertEqual(json.loads(urlopen.call_args.args[0].data)["max_tokens"], 300)

    def test_a_failure_never_carries_the_key(self):
        with mock.patch("urllib.request.urlopen", side_effect=_http_error(401)):
            with self.assertRaises(llm.UnavailableError) as caught:
                llm.complete([])
        self.assertNotIn(KEY, repr(caught.exception))
        self.assertIsNone(caught.exception.__cause__)

    def test_an_answer_cut_off_at_its_length_says_so(self):
        cut = _reply('{"reply": "Here is the whole te', finish_reason="length")
        with mock.patch("urllib.request.urlopen", return_value=cut), self.assertRaises(llm.UnavailableError) as caught:
            llm.complete([])
        self.assertEqual(caught.exception.reason, llm.UnavailableError.TOO_LONG)
