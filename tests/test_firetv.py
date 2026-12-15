import threading

from tests.test_review_flow import env, make_app  # noqa: F401 - fixture
from wordlens.capture import firetv
from wordlens.capture.firetv import (
    _UPTIME_MARK,
    CaptionFollower,
    Cue,
    FireTvError,
    NowPlaying,
    YouTubeCaptions,
    group_cues,
    parse_json3,
    parse_media_sessions,
)

DUMP = f"""
    Sessions Stack - have 3 sessions:
      package=com.amazon.firetv.youtube
      active=true
      state=PlaybackState {{state=3, position=1721, buffered position=0, speed=1.0, updated=396266087, actions=383, custom actions=[], active item id=-1, error=null}}
      metadata:size=4, description=I Solved 100 LeetCode Problems, Green Code, null
      queueTitle=null, size=0
      package=com.amazon.vizzini
      state=null
      metadata:size=1, description=null, null, null
      package=com.disney.disneyplus
      state=PlaybackState {{state=2, position=60000, buffered position=0, speed=0.0, updated=396000000, actions=0, custom actions=[], active item id=-1, error=null}}
      metadata:size=2, description=Loki, Glorious Purpose, null
{_UPTIME_MARK}
396276.087 1000.0
"""


def test_media_sessions_position_advances_while_playing():
    sessions = parse_media_sessions(DUMP)
    yt = sessions[0]
    assert (yt.package, yt.title, yt.channel, yt.playing) == (
        "com.amazon.firetv.youtube", "I Solved 100 LeetCode Problems", "Green Code", True)
    assert abs(yt.position - (1.721 + 10.0)) < 0.01  # 10 s desde la última actualización
    paused = sessions[1]
    assert paused.package == "com.disney.disneyplus" and not paused.playing and paused.position == 60.0
    assert len(sessions) == 2  # la sesión sin título se ignora


def test_title_with_commas_is_kept_whole():
    dump = DUMP.replace("I Solved 100 LeetCode Problems", "Yes, No, Maybe")
    assert parse_media_sessions(dump)[0].title == "Yes, No, Maybe"


def test_json3_and_grouping_into_sentences():
    data = {"events": [
        {"tStartMs": 0, "dDurationMs": 2000, "segs": [{"utf8": "they give you two words"}]},
        {"tStartMs": 2000, "dDurationMs": 100, "segs": [{"utf8": "\n"}]},
        {"tStartMs": 2100, "dDurationMs": 2000, "segs": [{"utf8": "and you have"}, {"utf8": " to find out"}]},
        {"tStartMs": 4200, "dDurationMs": 2000, "segs": [{"utf8": "if they're anagrams."}]},
        {"tStartMs": 6300, "dDurationMs": 2000, "segs": [{"utf8": "Next one."}]},
    ]}
    cues = parse_json3(data)
    assert [c.text for c in cues][1] == "and you have to find out"
    grouped = group_cues(cues)
    assert grouped[0].text == "they give you two words and you have to find out if they're anagrams."
    assert grouped[0].start == 0 and grouped[0].end == 6.2


def test_group_cues_caps_length_without_punctuation():
    cues = [Cue(i, i + 1, "one two three four five six") for i in range(10)]
    assert all(len(c.text.split()) <= 22 for c in group_cues(cues))


def test_follower_emits_once_and_skips_jumps():
    f = CaptionFollower([Cue(0, 2, "a"), Cue(3, 5, "b"), Cue(40, 42, "c"), Cue(100, 102, "d")])
    assert f.advance(1) == ["a"]
    assert f.advance(1.5) == []
    assert f.advance(3.5) == ["b"]
    assert f.advance(101) == ["d"]  # salto: "c" no se ha visto
    assert f.advance(0.5) == []  # volver atrás no repite


def test_captions_prefer_manual_and_ignore_auto_translations(monkeypatch):
    yc = YouTubeCaptions("en")
    seen = {}

    class FakeYdl:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def extract_info(self, vid, download):
            return info

    monkeypatch.setattr(yc, "_ydl", lambda **k: FakeYdl())

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def read(self):
            return b'{"events": [{"tStartMs": 0, "dDurationMs": 1000, "segs": [{"utf8": "Hello there."}]}]}'

    def fake_open(url, timeout):
        seen["url"] = url
        return Resp()

    monkeypatch.setattr("urllib.request.urlopen", fake_open)
    track = lambda name: [{"ext": "vtt", "url": "x"}, {"ext": "json3", "url": name}]  # noqa: E731

    info = {"language": "es", "subtitles": {}, "automatic_captions": {"en": track("auto-translated")}}
    assert yc.captions("v") == ("", [])  # vídeo en español: el "en" automático es una traducción

    info = {"language": "en", "subtitles": {"en-GB": track("manual")}, "automatic_captions": {"en": track("auto")}}
    kind, cues = yc.captions("v")
    assert kind == "manual" and seen["url"] == "manual" and cues[0].text == "Hello there."


class _InstantStop(threading.Event):
    """stop.wait() sin esperar: el bucle avanza al siguiente paso del guion."""

    def wait(self, timeout=None):
        return self.is_set()


def test_firetv_loop_follows_video_and_reports_status(env, monkeypatch):  # noqa: F811
    app = make_app(env)
    app.settings.firetv_address = "192.168.0.11"
    stop = _InstantStop()
    statuses = []
    app.on_stats(lambda st: statuses.append(st.source_status))
    video = lambda pos: NowPlaying("org.smarttube.stable", "A video", "A channel", pos, True)  # noqa: E731
    script = [FireTvError("offline"), None, video(0.5), video(1.0), video(4.0)]

    class FakeTv:
        def __init__(self, *a):
            self.serial, self.adb = "x:5555", "adb"

        def connect(self):
            if isinstance(script[0], FireTvError):
                raise script.pop(0)

        def now_playing(self):
            if not script:
                stop.set()
                return None
            return script.pop(0)

    class FakeCaptions:
        def __init__(self, lang):
            pass

        def lookup(self, title, channel):
            return [Cue(0, 2, "First line here."), Cue(3, 5, "Second line here.")]

    monkeypatch.setattr(firetv, "FireTv", FakeTv)
    monkeypatch.setattr(firetv, "YouTubeCaptions", FakeCaptions)
    app._firetv_loop(stop)

    assert [t for _, t in app.store.pending_lines(app.lang, 10)] == ["First line here.", "Second line here."]
    assert statuses[:5] == [
        "Connecting to the Fire TV…",
        "Fire TV not reachable (off or asleep?). Retrying…",
        "Waiting for a YouTube video on the Fire TV…",
        "Finding subtitles for “A video”…",
        "Now: “A video”",
    ]
