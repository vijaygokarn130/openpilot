#!/usr/bin/env python3
"""Regenerates the spoken prompt clips in selfdrive/assets/sounds/nav_voice from voice.CLIPS.

Uses the Piper TTS voice "en-us-libritts-high" (LibriTTS, CC BY 4.0). Setup:
  pip install piper-tts  # 1.9+
  curl -LO https://github.com/rhasspy/piper/releases/download/v0.0.2/voice-en-us-libritts-high.tar.gz && tar xzf voice-en-us-libritts-high.tar.gz
  python tools/nav_voice/generate_clips.py --model en-us-libritts-high.onnx

Each clip is written as raw mono little-endian int16 PCM at 16 kHz (voice_player.CLIP_RATE), trimmed of silence.
Raw PCM keeps the clips out of Git LFS, so a fork installs without a separate LFS bucket.
"""
import argparse
import io
import os
import wave

import numpy as np
from piper_tts import PiperVoice, SynthesisConfig

from openpilot.common.basedir import BASEDIR
from openpilot.selfdrive.navigation.voice import CLIPS
from openpilot.selfdrive.navigation.voice_player import CLIP_DIR, CLIP_RATE

SILENCE = 0.01  # amplitude under which leading/trailing audio is trimmed


def synthesize(voice, text: str, speaker: int) -> np.ndarray:
  buffer = io.BytesIO()
  with wave.open(buffer, 'wb') as wav:
    voice.synthesize_wav(text, wav, syn_config=SynthesisConfig(speaker_id=speaker, length_scale=0.95))
  buffer.seek(0)
  with wave.open(buffer, 'rb') as wav:
    rate = wav.getframerate()
    audio = np.frombuffer(wav.readframes(wav.getnframes()), dtype='<i2').astype(np.float32) / 32768
  loud = np.flatnonzero(np.abs(audio) > SILENCE)
  audio = audio[loud[0]:loud[-1] + 1] if len(loud) else audio
  times = np.arange(int(len(audio) * CLIP_RATE / rate)) * (rate / CLIP_RATE)
  audio = np.interp(times, np.arange(len(audio)), audio)
  return (audio / max(np.abs(audio).max(), 1e-3) * 0.9 * 32767).astype('<i2')


def main():
  parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  parser.add_argument('--model', required=True, help='Piper .onnx voice (its .onnx.json must sit next to it)')
  parser.add_argument('--speaker', type=int, default=0, help='speaker id for multi-speaker voices')
  parser.add_argument('--only', nargs='+', choices=sorted(CLIPS), metavar='NAME', help='regenerate just these clips')
  args = parser.parse_args()

  voice = PiperVoice.load(args.model)
  os.makedirs(CLIP_DIR, exist_ok=True)
  names = args.only or list(CLIPS)
  for name in names:
    synthesize(voice, CLIPS[name], args.speaker).tofile(os.path.join(CLIP_DIR, f'{name}.pcm'))
  print(f'wrote {len(names)} clips to {os.path.relpath(CLIP_DIR, BASEDIR)}')


if __name__ == '__main__':
  main()
