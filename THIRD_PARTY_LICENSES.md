# Third-party software, model weights, and fonts

The repository and Docker build contain application code. The worker fetches
weights separately into its model cache. Run `karaoke licenses --json models.json`
to export machine-readable model sources, pinned file names, and revisions.

## Model weights

| Model | Code | Weights and upstream terms |
|---|---|---|
| Demucs `htdemucs` and `htdemucs_ft` | [MIT](https://github.com/facebookresearch/demucs/blob/main/LICENSE) | The maintainer describes the original checkpoints as scientific-use weights, outside the code's MIT grant. [Maintainer statement](https://github.com/facebookresearch/demucs/issues/327) |
| MMS-300M forced aligner | [BSD-2-Clause wrapper](https://github.com/MahmoudAshraf97/ctc-forced-aligner/blob/main/LICENSE) | [Mahmoud Ashraf's MMS conversion](https://huggingface.co/MahmoudAshraf/mms-300m-1130-forced-aligner) uses [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). The worker loads the pinned Safetensors checkpoint. |
| Whisper medium, automatic lyrics | [Faster Whisper MIT](https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE) | [Systran's CTranslate2 checkpoint](https://huggingface.co/Systran/faster-whisper-medium) is based on [OpenAI Whisper, MIT](https://github.com/openai/whisper/blob/main/LICENSE). Downloaded on first use of automatic lyric transcription. |

The code dependency called `ctc-forced-aligner` is pinned to Mahmoud Ashraf's
upstream Git revision. The package with the same name from Deskpai on PyPI
provides a different API.

## Runtime software and fonts

| Component | License and source |
|---|---|
| FFmpeg and libx264 | The Debian build includes GPL components. See [FFmpeg licensing](https://ffmpeg.org/legal.html) and package notices under `/usr/share/doc/ffmpeg/`. |
| libass | [ISC](https://github.com/libass/libass/blob/master/COPYING) |
| Noto Sans | [SIL Open Font License 1.1](https://github.com/google/fonts/blob/main/ofl/notosans/OFL.txt). Docker uses the Debian `fonts-noto-core` package and its notice under `/usr/share/doc/fonts-noto-core/`. |
| yt-dlp | [Unlicense](https://github.com/yt-dlp/yt-dlp/blob/master/LICENSE); downloads public YouTube audio in the worker. |
| FastAPI | [MIT](https://github.com/fastapi/fastapi/blob/master/LICENSE) |
| Uvicorn | [BSD-3-Clause](https://github.com/encode/uvicorn/blob/main/LICENSE.md) |
| Pydantic | [MIT](https://github.com/pydantic/pydantic/blob/main/LICENSE) |
| RQ | [BSD-2-Clause](https://github.com/rq/rq/blob/master/LICENSE) |
| Redis | [Source and license options by release](https://redis.io/legal/licenses/) |
| redis-py | [MIT](https://github.com/redis/redis-py/blob/master/LICENSE) |
| PyTorch | [BSD-3-Clause](https://github.com/pytorch/pytorch/blob/main/LICENSE) |
| Indic transliteration | [MIT](https://github.com/indic-transliteration/indic_transliteration/blob/master/LICENSE.md) |
| CTranslate2 | [MIT](https://github.com/OpenNMT/CTranslate2/blob/master/LICENSE) |
| React | [MIT](https://github.com/facebook/react/blob/main/LICENSE) |
| Vite | [MIT](https://github.com/vitejs/vite/blob/main/LICENSE) |
| Lucide | [ISC](https://github.com/lucide-icons/lucide/blob/main/LICENSE) |
| NGINX | [BSD-2-Clause](https://nginx.org/LICENSE) |
| Typer and Rich | MIT. [Typer](https://github.com/fastapi/typer), [Rich](https://github.com/Textualize/rich) |
| pydantic-settings | [MIT](https://github.com/pydantic/pydantic-settings) |
| python-multipart, aiofiles | Apache-2.0. [python-multipart](https://github.com/Kludex/python-multipart), [aiofiles](https://github.com/Tinche/aiofiles) |
| regex, unicodedata2 | Apache-2.0 with CNRI-Python for regex. [regex](https://pypi.org/project/regex/), [unicodedata2](https://pypi.org/project/unicodedata2/) |
| HTTPX and sse-starlette | BSD-3-Clause. [HTTPX](https://github.com/encode/httpx), [sse-starlette](https://github.com/sysid/sse-starlette) |
| filelock | [MIT](https://pypi.org/project/filelock/) |
| TorchCodec | [BSD-3-Clause](https://github.com/pytorch/torchcodec) |
| Hugging Face Hub and Transformers | Apache-2.0. [Hub client](https://github.com/huggingface/huggingface_hub), [Transformers](https://github.com/huggingface/transformers) |

Frontend versions are recorded in `frontend/package-lock.json`. Selected CPU
model runtime versions are in `docker/constraints-cpu.txt`.
