# Adobe Media Encoder in the forge (watch folders)

Media Encoder cannot be driven from another program (no COM, no command line). It watches folders. The forge keeps its
watch folders on D: in `engines\media_encoder\watch\<preset>\`; the job `ame_encode` copies a video into one, starts Media
Encoder if it is not open, waits for the result in that folder's `Output\` and files it as a finished job (Review).

**Godot plays only Ogg Theora** in its core. Media Encoder cannot write it, so `theora: true` turns the result into an
.ogv with ffmpeg as well (the job `theora` does only that step). A video for the game: master in Media Encoder, .ogv by
ffmpeg. A trailer for YouTube: Media Encoder alone.

## Once, by hand (per preset)

1. Open Adobe Media Encoder.
2. Window → Watch Folders. Click **+** (Add Folder) and pick `D:\RPG_Forge\engines\media_encoder\watch\h264_master`.
3. In the row that appears, set the format to **H.264** and the preset to **Match Source – Adaptive High Bitrate**, and set
   the output location to the folder's own `Output` (the default).
4. Tick **Auto-Start Watch Folders** at the top of the Watch Folders panel, so a video dropped in is encoded without a
   click. (If your version names it differently, the setting is the one that starts watch folders by themselves.)

Another preset is another folder under `watch\` added the same way (its folder name is the `preset` a job asks for).

Tests: `tests/test_build116_f2_mediaencoder.py` (a stand-in plays Media Encoder).
