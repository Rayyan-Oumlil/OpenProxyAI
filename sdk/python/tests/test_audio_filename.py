import httpx
import pytest
import respx

from openproxy import OpenProxy

BASE = "http://gateway.test"


@respx.mock
@pytest.mark.parametrize("head, name", [
    (b"RIFF\x00\x00\x00\x00WAVE", b'filename="audio.wav"'),
    (b"ID3\x04\x00", b'filename="audio.mp3"'),
    (b"\x00\x00\x00\x20ftypM4A ", b'filename="audio.m4a"'),
    (b"OggS\x00", b'filename="audio.ogg"'),
])
def test_raw_audio_bytes_are_named_after_their_format(head, name):
    route = respx.post(f"{BASE}/v1/audio/transcriptions").mock(return_value=httpx.Response(200, json={"text": "hi"}))
    OpenProxy(api_key="k").audio.transcribe("openai/whisper-1", head + b"data")
    assert name in route.calls[0].request.content
