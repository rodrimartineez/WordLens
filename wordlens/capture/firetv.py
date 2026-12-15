"""Fuente de subtítulos "Fire TV": lo que se ve en YouTube en un Fire TV Stick.

Sin capturas de pantalla:
  1. Por ADB (depuración por red) se pregunta al Fire TV qué vídeo suena y por
     qué segundo va (sesión multimedia de Android: título, canal, posición).
  2. Se localiza ese vídeo en YouTube (título + canal) y se descargan sus
     subtítulos como texto, una sola vez por vídeo.
  3. CaptionFollower entrega cada frase cuando el vídeo llega a ella.

Sólo YouTube (app oficial y SmartTube): los subtítulos de otras plataformas
no son públicos.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import urllib.request
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

log = logging.getLogger(__name__)

ADB_PORT = 5555
# Apps cuyos vídeos se buscan en YouTube.
YOUTUBE_PACKAGES = frozenset({
    "com.amazon.firetv.youtube",  # YouTube oficial de Fire TV
    "org.smarttube.stable",
    "org.smarttube.beta",
    "com.teamsmart.videomanager.tv",  # SmartTube anterior a 2025
    "com.liskovsoft.smarttubetv.beta",
})
PLAYING, PAUSED = 3, 2
_UPTIME_MARK = "__WORDLENS_UPTIME__"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class FireTvError(Exception):
    """El Fire TV no está accesible por ADB."""


@dataclass(frozen=True)
class NowPlaying:
    package: str
    title: str
    channel: str
    position: float  # segundos, ya corregidos con el tiempo transcurrido
    playing: bool

    @property
    def video_key(self) -> tuple[str, str]:
        return self.title, self.channel


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str


# ------------------------------------------------------------------- ADB
def find_adb(configured: str = "") -> str | None:
    """adb.exe: el configurado, el del PATH o el del SDK de Android."""
    candidates = [configured] if configured else []
    candidates.append(shutil.which("adb") or "")
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidates.append(str(Path(local) / "Android" / "Sdk" / "platform-tools" / "adb.exe"))
    return next((c for c in candidates if c and Path(c).is_file()), None)


def parse_media_sessions(dump: str) -> list[NowPlaying]:
    """Sesiones con vídeo de `dumpsys media_session; echo MARK; cat /proc/uptime`."""
    body, _, tail = dump.partition(_UPTIME_MARK)
    try:
        uptime_ms = float(tail.split()[0]) * 1000
    except (IndexError, ValueError):
        uptime_ms = None
    sessions = []
    for block in body.split("package=")[1:]:
        package = block.split(None, 1)[0] if block.strip() else ""
        st = re.search(r"state=PlaybackState \{state=(\d+), position=(\d+),.*?speed=([\d.]+), updated=(\d+)", block)
        desc = re.search(r"description=(.*)", block)
        if not st or not desc:
            continue
        # description = "título, subtítulo, descripción" (el título puede llevar comas).
        parts = desc.group(1).strip().rsplit(", ", 2)
        title = parts[0].strip() if parts else ""
        channel = parts[1].strip() if len(parts) > 1 else ""
        if not title or title == "null":
            continue
        state, pos_ms, speed, updated = int(st.group(1)), int(st.group(2)), float(st.group(3)), int(st.group(4))
        if state not in (PLAYING, PAUSED):
            continue
        if state == PLAYING and uptime_ms is not None and uptime_ms >= updated:
            pos_ms += (uptime_ms - updated) * speed
        sessions.append(NowPlaying(package, title, "" if channel == "null" else channel, pos_ms / 1000,
                                   state == PLAYING))
    return sessions


class FireTv:
    def __init__(self, address: str, adb_path: str = "") -> None:
        host = address.strip()
        self.serial = host if ":" in host else f"{host}:{ADB_PORT}"
        self.adb = find_adb(adb_path)

    def _run(self, *args: str, timeout: float = 10) -> str:
        if not self.adb:
            raise FireTvError("adb.exe was not found (install Android platform-tools).")
        try:
            out = subprocess.run(
                [self.adb, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=timeout, creationflags=_NO_WINDOW,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise FireTvError(f"adb failed: {exc}") from exc
        if out.returncode != 0:
            raise FireTvError((out.stderr or out.stdout).strip() or f"adb exited with {out.returncode}")
        return out.stdout

    def connect(self) -> None:
        out = self._run("connect", self.serial, timeout=15)
        if "connected" not in out or "cannot" in out or "failed" in out:
            raise FireTvError(out.strip() or f"Could not connect to {self.serial}")
        state = self._run("-s", self.serial, "get-state").strip()
        if state != "device":
            raise FireTvError(
                f"The Fire TV answered '{state}'. Accept the USB debugging prompt on the TV."
                if state == "unauthorized" else f"Fire TV not ready ({state})."
            )

    def now_playing(self) -> NowPlaying | None:
        """El vídeo de YouTube que se está viendo (reproduciendo o en pausa), si hay."""
        dump = self._run("-s", self.serial, "shell", f"dumpsys media_session; echo {_UPTIME_MARK}; cat /proc/uptime")
        sessions = [s for s in parse_media_sessions(dump) if s.package in YOUTUBE_PACKAGES]
        return next((s for s in sessions if s.playing), sessions[0] if sessions else None)


# ------------------------------------------------------------ subtítulos
def parse_json3(data: dict) -> list[Cue]:
    """Subtítulos de YouTube en formato json3 -> frases con su tiempo."""
    cues = []
    for ev in data.get("events", []):
        text = " ".join("".join(s.get("utf8", "") for s in ev.get("segs") or []).split())
        if not text:
            continue
        start = ev.get("tStartMs", 0) / 1000
        cues.append(Cue(start, start + ev.get("dDurationMs", 0) / 1000, text))
    return cues


def group_cues(cues: list[Cue], min_words: int = 8, max_words: int = 22) -> list[Cue]:
    """Une fragmentos cortos (los automáticos vienen a trozos de 6-8 palabras) en
    frases con contexto suficiente para la extracción y la traducción."""
    out: list[Cue] = []
    buf: list[Cue] = []

    def flush() -> None:
        if buf:
            out.append(Cue(buf[0].start, max(c.end for c in buf), " ".join(c.text for c in buf)))
            buf.clear()

    for cue in cues:
        if buf and len(" ".join(c.text for c in buf + [cue]).split()) > max_words:
            flush()
        buf.append(cue)
        words = sum(len(c.text.split()) for c in buf)
        if words >= min_words and re.search(r"[.!?…]['\"”)]?$", cue.text) or words >= max_words:
            flush()
    flush()
    return out


class YouTubeCaptions:
    """Localiza un vídeo por título y canal y descarga sus subtítulos (yt-dlp)."""

    def __init__(self, lang: str) -> None:
        self.lang = lang
        self._cache: dict[tuple[str, str], list[Cue]] = {}

    def _ydl(self, **extra):
        import yt_dlp

        return yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "skip_download": True,
                                 "logger": _QuietLogger(), **extra})

    def find_video(self, title: str, channel: str) -> str | None:
        with self._ydl(extract_flat=True) as ydl:
            res = ydl.extract_info(f"ytsearch10:{title} {channel}".strip(), download=False)
        best, best_score = None, 0.0
        for e in res.get("entries") or []:
            same_channel = not channel or _norm(e.get("channel") or e.get("uploader") or "") == _norm(channel)
            score = SequenceMatcher(None, _norm(e.get("title") or ""), _norm(title)).ratio()
            if same_channel and score > best_score:
                best, best_score = e.get("id"), score
        return best if best_score >= 0.9 else None

    def captions(self, video_id: str) -> tuple[str, list[Cue]]:
        """("manual"|"auto"|"", frases) en el idioma de origen. Nunca traducciones automáticas."""
        with self._ydl() as ydl:
            info = ydl.extract_info(video_id, download=False)
        lang = self.lang
        manual = info.get("subtitles") or {}
        auto = info.get("automatic_captions") or {}
        video_lang = (info.get("language") or "").split("-")[0]
        choices = [("manual", manual, k) for k in sorted(manual) if k.split("-")[0] == lang]
        if f"{lang}-orig" in auto:
            choices.append(("auto", auto, f"{lang}-orig"))
        elif lang in auto and video_lang in ("", lang):
            choices.append(("auto", auto, lang))
        for kind, tracks, key in choices:
            url = next((f["url"] for f in tracks[key] if f.get("ext") == "json3"), None)
            if url:
                with urllib.request.urlopen(url, timeout=20) as resp:
                    return kind, group_cues(parse_json3(json.load(resp)))
        return "", []

    def lookup(self, title: str, channel: str) -> list[Cue]:
        key = (title, channel)
        if key not in self._cache:
            cues: list[Cue] = []
            video_id = self.find_video(title, channel)
            if video_id:
                kind, cues = self.captions(video_id)
                log.info("Fire TV: «%s» (%s) -> %s, subtítulos %s: %d frases",
                         title, channel, video_id, kind or "ninguno", len(cues))
            else:
                log.info("Fire TV: no se encontró «%s» (%s) en YouTube", title, channel)
            self._cache[key] = cues
        return self._cache[key]


class CaptionFollower:
    """Entrega cada frase cuando la reproducción llega a ella, una sola vez.

    Si se salta hacia delante, lo saltado no se entrega (no se ha visto); si se
    vuelve atrás, lo ya entregado no se repite.
    """

    LATE_SECONDS = 15.0  # frases más antiguas que esto respecto a la posición: saltadas

    def __init__(self, cues: list[Cue]) -> None:
        self.cues = cues
        self._done: set[int] = set()

    def advance(self, position: float) -> list[str]:
        out = []
        for i, cue in enumerate(self.cues):
            if cue.start > position:
                break
            if i not in self._done and position - cue.start <= self.LATE_SECONDS:
                self._done.add(i)
                out.append(cue.text)
        return out


def _norm(text: str) -> str:
    return " ".join(text.casefold().split())


class _QuietLogger:
    def debug(self, msg: str) -> None:
        pass

    def warning(self, msg: str) -> None:
        log.debug("yt-dlp: %s", msg)

    def error(self, msg: str) -> None:
        log.warning("yt-dlp: %s", msg)
