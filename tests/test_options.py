from linkshare import options as o


def val(args, opt):
    return args[args.index(opt) + 1]


def test_video_resolution_and_mp4():
    a = o.ytdlp_args(o.VIDEO, 720, None)
    assert "height<=720" in val(a, "-f")
    assert val(a, "--merge-output-format") == "mp4"
    assert "-x" not in a and "--embed-thumbnail" not in a


def test_video_default_1080():
    assert "height<=1080" in val(o.ytdlp_args(o.VIDEO, None, None), "-f")


def test_audio_mp3_samplerate_and_cover():
    a = o.ytdlp_args(o.AUDIO, None, 48000)
    assert "-x" in a and val(a, "--audio-format") == "mp3"
    assert val(a, "--postprocessor-args") == "ExtractAudio:-ar 48000"
    assert "--embed-thumbnail" in a and val(a, "--convert-thumbnails") == "jpg"


def test_common_flags():
    for t in (o.VIDEO, o.AUDIO):
        a = o.ytdlp_args(t, None, None)
        assert "--no-playlist" in a and "--force-ipv4" in a and "--newline" in a
        assert val(a, "--sleep-requests") == "1"


def test_khz_and_labels():
    assert o.format_khz(44100) == "44.1"
    assert o.format_khz(48000) == "48"
    assert o.format_khz(22050) == "22.05"
    assert o.option_label(o.AUDIO, None, 32000) == "음성 32 kHz"
    assert o.option_label(o.VIDEO, 2160, None) == "영상 2160p"


def test_progress():
    assert o.parse_progress("[ytshare] 50 200 NA") == 25.0
    assert o.parse_progress("[ytshare] 50 NA 100") == 50.0
    assert o.parse_progress("[ytshare] 50 NA NA") is None
    assert o.parse_progress("[download] 10%") is None
    assert o.parse_progress("[ytshare] 300 200 NA") == 100.0


def test_errors():
    assert o.is_bot_check("ERROR: [youtube] x: Sign in to confirm you’re not a bot")
    assert not o.is_bot_check(None)
    assert o.is_thumbnail_error("ERROR: Postprocessing: [EmbedThumbnail] Conversion failed")
    assert not o.is_thumbnail_error("ERROR: HTTP Error 403: Forbidden")
    raw = "WARNING: a\n[download] x\nERROR: unable to download video data: HTTP Error 403: Forbidden\n"
    assert o.summarize_error(raw).startswith("ERROR: unable")
    assert "403" in o.friendly_error(raw)
    assert o.summarize_error("  ") is None
