import subprocess

from imageio_ffmpeg import get_ffmpeg_exe


def preview(paths):
    command = [get_ffmpeg_exe(), "-nostdin", "-v", "error"]
    for path in paths:
        command += ["-protocol_whitelist", "file", "-f", "mp3", "-i", str(path)]
    filters = "".join(
        f"[{i}:a]atrim=start=4:duration=20,asetpts=PTS-STARTPTS,"
        f"afade=t=in:d=0.3,afade=t=out:st=18:d=2[a{i}];"
        for i in range(2)
    )
    audio = subprocess.run(
        command
        + [
            "-filter_complex",
            filters + "[a0][a1]concat=n=2:v=0:a=1",
            "-t",
            "40",
            "-b:a",
            "128k",
            "-f",
            "mp3",
            "pipe:1",
        ],
        timeout=45,
        check=True,
        capture_output=True,
    ).stdout
    if len(audio) < 600000:
        raise ValueError("Incomplete preview")
    return audio
