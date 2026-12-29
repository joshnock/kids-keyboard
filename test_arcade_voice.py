#!/usr/bin/env python3
"""Letter Invaders speaks letters through the Grok voice pipeline.

The xAI HTTP layer is mocked: no key is needed and nothing leaves the box.
"""

import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import kids_arcade
import kids_voice
from kids_mix import Speaker
from kids_voice import VoiceLibrary, VoiceRoster, letter_phrases, prefetch

FAKE_MP3 = b"ID3" + b"\x00" * 200


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False


class FakeMix:
    def __init__(self):
        self.played = []

    def play(self, pcm, on_done=None):
        self.played.append(pcm)
        if on_done is not None:
            on_done()
        return True

    def stop(self):
        pass

    def close(self):
        pass

    def warm(self):
        pass


class FakeApi:
    """Stands in for urllib.request.urlopen against api.x.ai."""

    def __init__(self, status=200):
        self.status = status
        self.requests = []

    def __call__(self, request, timeout=None):
        body = json.loads(request.data.decode())
        self.requests.append((request.full_url, body, timeout))
        if self.status != 200:
            raise urllib.error.HTTPError(
                request.full_url, self.status, "error", {}, io.BytesIO(b"{}")
            )
        return FakeResponse(FAKE_MP3)


class ArcadeVoiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.library = VoiceLibrary(self.tmp.name, api_key="test-key-not-real", voice="eve")
        self.mix = FakeMix()
        self.spoken_locally = []

        def speak(text):
            self.spoken_locally.append(text)
            return b"espeak-pcm"

        self.speaker = Speaker(
            library=self.library,
            mix=self.mix,
            decode=lambda path: b"grok-pcm:" + os.path.basename(str(path)).encode(),
            speak=speak,
            dispatch=lambda fn: fn(),
            synchronous=True,
            roster=VoiceRoster(("eve",), ""),
        )

    def say_letter(self, char):
        self.speaker.say(kids_arcade.letter_voice_text(char))

    def test_a_popped_letter_is_fetched_from_the_grok_tts_api_and_played(self):
        api = FakeApi()
        with mock.patch.object(kids_voice.urllib.request, "urlopen", api):
            self.say_letter("b")
        self.assertEqual(len(api.requests), 1)
        url, body, timeout = api.requests[0]
        self.assertEqual(url, "https://api.x.ai/v1/tts")
        self.assertEqual(body, {"text": "B", "voice_id": "eve", "language": "en"})
        self.assertEqual(timeout, kids_voice.REQUEST_TIMEOUT)
        self.assertEqual(len(self.mix.played), 1)
        self.assertTrue(self.mix.played[0].startswith(b"grok-pcm:"))
        self.assertEqual(self.spoken_locally, [])

    def test_a_cached_clip_is_played_without_calling_the_api(self):
        api = FakeApi()
        with mock.patch.object(kids_voice.urllib.request, "urlopen", api):
            self.say_letter("c")
            self.say_letter("C")
        self.assertEqual(len(api.requests), 1)
        self.assertEqual(len(self.mix.played), 2)

    def test_out_of_credits_falls_back_to_espeak_and_pauses_downloads(self):
        api = FakeApi(status=402)
        with mock.patch.object(kids_voice.urllib.request, "urlopen", api), \
                mock.patch("sys.stderr", new=io.StringIO()):
            self.say_letter("d")
            self.say_letter("e")
        # One failed request, then the outage backoff stops further calls.
        self.assertEqual(len(api.requests), 1)
        self.assertTrue(self.library.billing)
        self.assertEqual(self.spoken_locally, ["D", "E"])
        self.assertEqual(self.mix.played, [b"espeak-pcm", b"espeak-pcm"])

    def test_a_clip_cached_in_another_voice_is_used_first(self):
        api = FakeApi()
        with mock.patch.object(kids_voice.urllib.request, "urlopen", api):
            self.library.clip("F", "ara")
        self.speaker.roster = VoiceRoster(("eve", "ara"), "")
        self.library.note_outage = lambda *a, **k: None
        broken = FakeApi(status=402)
        with mock.patch.object(kids_voice.urllib.request, "urlopen", broken):
            self.say_letter("f")
        self.assertEqual(broken.requests, [])
        self.assertEqual(self.spoken_locally, [])
        self.assertEqual(len(self.mix.played), 1)

    def test_a_to_z_prefetch_uses_the_api_once_per_letter(self):
        api = FakeApi()
        with mock.patch.object(kids_voice.urllib.request, "urlopen", api):
            summary = prefetch(self.library, letter_phrases(), ["eve"], workers=2)
        self.assertEqual(summary["saved"], 26)
        sent = sorted(body["text"] for _url, body, _t in api.requests)
        self.assertEqual(len(sent), 26)
        self.assertIn("zee", sent)
        self.assertIn("A", sent)

    def test_no_key_means_no_request_and_a_local_voice(self):
        self.library.api_key = ""
        api = FakeApi()
        with mock.patch.object(kids_voice.urllib.request, "urlopen", api), \
                mock.patch("sys.stderr", new=io.StringIO()):
            self.say_letter("g")
        self.assertEqual(api.requests, [])
        self.assertEqual(self.spoken_locally, ["G"])


if __name__ == "__main__":
    unittest.main()
