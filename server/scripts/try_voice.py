"""Try the voice path live against Sarvam, with your own key in server/.env.

    uv run --env-file .env python -m scripts.try_voice --audio answer.wav --lang hi
    uv run --env-file .env python -m scripts.try_voice --lang mr --reply "What do you want to do next?"

With --audio: speech to text in the student's language, then the English the agents would see.
Then the reply (--reply, English) is translated, spoken, and saved to --out.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path
from typing import cast

from kaabil.core.config import load_settings
from kaabil.integrations.sarvam import SarvamError
from kaabil.services.voice_service import AudioTooLong, build_voice_service
from kaabil.shared.common import Lang

DEFAULT_REPLY = "Thank you! What would you like to do in future?"


async def run(audio: Path | None, lang: Lang, reply: str, out: Path) -> int:
    voice = build_voice_service(load_settings())
    if voice is None:
        print("SARVAM_API_KEY is not set. Put it in server/.env and run with: uv run --env-file .env ...")
        return 2
    try:
        if audio is not None:
            t = time.perf_counter()
            heard = await voice.hear(audio.read_bytes(), audio.name, lang)
            print(f"heard ({time.perf_counter() - t:.1f} s)")
            print(f"  {lang}: {heard.text or '(nothing heard)'}")
            print(f"  en: {heard.text_en or '(nothing heard)'}")
        t = time.perf_counter()
        spoken = await voice.say(reply, lang)
        out.write_bytes(spoken.audio_wav)
        print(f"said ({time.perf_counter() - t:.1f} s)")
        print(f"  en: {reply}")
        print(f"  {lang}: {spoken.text}")
        print(f"  audio: {out}")
        return 0
    except (SarvamError, AudioTooLong, ValueError) as ex:
        print(f"failed: {ex}")
        return 1
    finally:
        await voice.aclose()


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--audio", type=Path, help="a recorded answer, at most 30 s (wav, mp3, m4a, ogg...)")
    ap.add_argument("--lang", choices=["hi", "mr", "en"], default="hi")
    ap.add_argument("--reply", default=DEFAULT_REPLY, help="the agent's reply in English")
    ap.add_argument("--out", type=Path, default=Path("reply.wav"))
    a = ap.parse_args(argv)
    if a.audio is not None and not a.audio.exists():
        ap.error(f"no such file: {a.audio}")
    return asyncio.run(run(a.audio, cast(Lang, a.lang), a.reply, a.out))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
