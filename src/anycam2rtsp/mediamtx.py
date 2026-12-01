from __future__ import annotations

from pathlib import Path

import yaml

import re

from .config import AppConfig, CameraConfig, ConfigError
from .ffmpeg_cmd import build_capture_command, command_string


class NoCamerasForHostError(ConfigError):
    """Raised when a host filter selects no cameras.

    Writing an empty `paths:` would start a server that serves nothing and
    reports nothing wrong, which is worse than failing here.
    """


_BITRATE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([kKmM]?)\s*$")


def parse_bitrate(value: str) -> int:
    """Turn an ffmpeg-style bitrate ("4M", "800k", "4000000") into bits/s.

    ffmpeg accepts these strings directly; MediaMTX's rpiCameraBitrate
    wants an integer.
    """
    m = _BITRATE.match(str(value))
    if m is None:
        raise ConfigError(
            f"bitrate {value!r} is not valid; use bits/s with an optional "
            f"k or M suffix, e.g. 4M or 800k")
    scale = {"": 1, "k": 1_000, "m": 1_000_000}[m.group(2).lower()]
    return round(float(m.group(1)) * scale)


def _rpicamera_path(cam: CameraConfig) -> dict:
    """MediaMTX's native Pi camera source: libcamera capture plus the Pi's
    hardware H.264 encoder inside MediaMTX, so no ffmpeg to supervise."""
    v, e, s = cam.video, cam.encode, cam.source
    path = {
        "source": "rpiCamera",
        "rpiCameraWidth": v.width,
        "rpiCameraHeight": v.height,
        "rpiCameraFPS": v.fps,
        "rpiCameraBitrate": parse_bitrate(e.bitrate),
        "rpiCameraIDRPeriod": e.gop,
    }
    if s.mode:
        path["rpiCameraMode"] = s.mode
    path["rpiCameraHFlip"] = s.hflip
    path["rpiCameraVFlip"] = s.vflip
    return path


def render_mediamtx_config(config: AppConfig, *,
                           hw_mjpeg_decode: bool = True,
                           host: str | None = None) -> str:
    """Render mediamtx.yml: one path per camera, each running its own ffmpeg.

    `runOnInitRestart` provides supervision layer 1 — a camera whose ffmpeg
    dies (unplugged, driver fault) is restarted by MediaMTX without any
    involvement from our code, and without affecting other paths.

    Only cameras served by `host` are rendered: `host=None` selects the
    cameras with no `host` (the Windows machine, as before), and a Pi's
    address selects that Pi's cameras.
    """
    cameras = [c for c in config.cameras if c.host == host]
    if not cameras:
        where = f"host {host!r}" if host else "the Windows host (no 'host')"
        raise NoCamerasForHostError(f"no cameras configured for {where}")

    paths = {}
    for cam in cameras:
        if cam.source.type == "rpiCamera":
            paths[cam.id] = _rpicamera_path(cam)
            continue
        url = f"rtsp://127.0.0.1:{config.server.rtsp_port}/{cam.id}"
        argv = build_capture_command(cam, url,
                                     hw_mjpeg_decode=hw_mjpeg_decode)
        paths[cam.id] = {
            "runOnInit": command_string(argv),
            "runOnInitRestart": True,
        }

    doc = {
        "rtspAddress": f":{config.server.rtsp_port}",
        "protocols": ["tcp"],
        "logLevel": "info",
        # This system publishes and consumes RTSP only. RTMP/HLS/SRT each
        # bind their own fixed default port (1935/8888/8890) regardless of
        # rtspAddress, so leaving them enabled means an orphaned MediaMTX
        # process (e.g. from a crashed client) squats on those ports and
        # breaks the next instance's startup with a misleading bind error.
        # WebRTC stays enabled: the design relies on it for browser
        # inspection of a camera. A caller running more than one instance
        # at once (e.g. the integration test fixture) is responsible for
        # giving it non-default, non-colliding ports.
        "rtmp": False,
        "hls": False,
        "srt": False,
        "webrtc": True,
    }
    if any(c.source.type == "rpiCamera" for c in cameras):
        # Pi configs only: MediaMTX >= v1.21 also opens MoQ listeners by
        # default, but the Windows bundle's pinned v1.9.3 rejects the key.
        doc["moq"] = False
    doc["paths"] = paths
    return yaml.safe_dump(doc, sort_keys=False, default_flow_style=False)


def write_mediamtx_config(config: AppConfig, path: str | Path, *,
                          hw_mjpeg_decode: bool = True,
                          host: str | None = None) -> Path:
    out = Path(path)
    out.write_text(render_mediamtx_config(
        config, hw_mjpeg_decode=hw_mjpeg_decode, host=host))
    return out
