"""Plug-in: Adobe Media Encoder through its watch folders, and Ogg Theora for Godot (BUILD 116, on the owner's word).

Media Encoder has no way in from another program (no COM, no command line). What it does have is **watch folders**: a
folder it watches, with a preset; any video put there is encoded into the folder's Output subfolder. So the forge keeps
its watch folders on D: (engines/media_encoder/watch/<preset>/), and the job `ame_encode` puts a copy of the video in the
right one, starts Media Encoder if it is not open, waits for the result in Output/ and files it as a finished job.

Godot plays only Ogg Theora in its core (its own documentation, "Playing videos"). Media Encoder cannot write Theora, so
`theora: true` turns the result into an .ogv with ffmpeg (libtheora + libvorbis, the settings Godot recommends) — the
same ffmpeg the forge's film tools use. A video for the game: Media Encoder for the master, ffmpeg for the .ogv. A
trailer for YouTube: Media Encoder alone.

The one thing done by hand, once per preset: add the watch folder in Media Encoder (the steps are in docs/MEDIA_ENCODER.md).
Nothing here names a game.
"""
from __future__ import annotations

DEPENDS = ("forge.plugins.mediaencoder.jobs",)

JOB_TYPES = {
    "ame_encode": {"needs": "cpu", "required": ["input"],
                   "optional": {"preset": "h264_master", "theora": False, "minutes": 60, "theora_quality": 7},
                   "doc": "Adobe Media Encoder (a watch folder on D: with its preset) encodes a video; with theora: true the "
                          "result is also made into an Ogg Theora .ogv for Godot (ffmpeg). Media Encoder is started if it is "
                          "not open; Windows only."},
    "theora": {"needs": "cpu", "required": ["input"], "optional": {"theora_quality": 7, "audio_quality": 6},
               "doc": "Any video into Ogg Theora (.ogv) for Godot, with ffmpeg (libtheora, libvorbis)."},
}


def _lazy(name):
    def run(job, ctx, out):
        from . import jobs
        return jobs.HANDLERS[name](job, ctx, out)
    run.__name__ = name
    return run


HANDLERS = {t: _lazy(t) for t in JOB_TYPES}
