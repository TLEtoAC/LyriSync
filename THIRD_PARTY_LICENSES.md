# THIRD_PARTY_LICENSES.md — Karaoke Forge

This file documents the licences of all third-party libraries and ML models used by
Karaoke Forge.  It is maintained manually; `karaoke licenses --json` produces a
machine-readable companion manifest.

**Last verified: Phase 0** — full verification happens in Phase 11.

---

## ML Models

### Demucs `htdemucs_ft` (vocal/instrumental separation)

- **Used by:** `stages/separation.py`
- **Code licence:** MIT — https://github.com/facebookresearch/demucs/blob/main/LICENSE
- **Model weights licence:** See https://github.com/facebookresearch/demucs#license
  (htdemucs_ft weights are released under a separate terms; verify before commercial use)
- **Commercial use:** Consult the model weights licence; code is MIT.
- **Downloaded at:** first run by `torch.hub` / `demucs` library.

### MMS Forced Aligner (ctc-forced-aligner, Wav2Vec2 MMS)

- **Used by:** `stages/alignment.py`
- **Code licence:** BSD-2-Clause (Mahmoud Ashraf's ctc-forced-aligner wrapper)
- **Model weights licence:** Creative Commons Attribution-NonCommercial 4.0 International
  (CC-BY-NC-4.0) — https://creativecommons.org/licenses/by-nc/4.0/
- **⚠️ NON-COMMERCIAL USE ONLY.**
- **Downloaded at:** first run through Hugging Face Hub from a pinned model revision.

### faster-whisper medium (Hindi draft transcription, Phase 10 only)

- **Used by:** `stages/asr_assist.py` (optional, behind `KARAOKE_ENABLE_ASR_ASSIST=true`)
- **Code licence:** MIT — https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE
- **Model weights licence:** MIT (OpenAI Whisper) — https://github.com/openai/whisper/blob/main/LICENSE
- **Commercial use:** Yes (MIT).
- **Downloaded at:** first run by `faster-whisper` / Hugging Face Hub.

---

## Key Python Libraries

| Library | Licence | URL |
|---------|---------|-----|
| FastAPI | MIT | https://github.com/tiangolo/fastapi/blob/master/LICENSE |
| uvicorn | BSD-2-Clause | https://github.com/encode/uvicorn/blob/master/LICENSE.md |
| Pydantic | MIT | https://github.com/pydantic/pydantic/blob/main/LICENSE |
| pydantic-settings | MIT | https://github.com/pydantic/pydantic-settings/blob/main/LICENSE |
| RQ (Redis Queue) | BSD-2-Clause | https://github.com/rq/rq/blob/master/LICENSE |
| redis-py | MIT | https://github.com/redis/redis-py/blob/master/LICENSE |
| Typer | MIT | https://github.com/tiangolo/typer/blob/master/LICENSE |
| Rich | MIT | https://github.com/Textualize/rich/blob/master/LICENSE |
| indic-transliteration | MIT | https://github.com/indic-transliteration/indic_transliteration/blob/master/LICENSE.md |
| regex | Apache-2.0 | https://github.com/mrabarnett/mrab-regex/blob/hg/LICENSE.txt |
| aiofiles | Apache-2.0 | https://github.com/Tinche/aiofiles/blob/main/LICENSE |
| sse-starlette | BSD-2-Clause | https://github.com/sysid/sse-starlette/blob/main/LICENSE |
| httpx | BSD-3-Clause | https://github.com/encode/httpx/blob/master/LICENSE.md |
| demucs (code) | MIT | https://github.com/facebookresearch/demucs/blob/main/LICENSE |
| ctc-forced-aligner (code) | BSD-2-Clause | https://github.com/MahmoudAshraf97/ctc-forced-aligner/blob/main/LICENSE |
| faster-whisper (code) | MIT | https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE |

---

## Fonts (Phase 11)

Fonts bundled in the Docker image will be listed here with their licences.
Noto Sans is planned (SIL Open Font Licence 1.1).

---

> **Note:** This file is a stub in Phase 0.  Phase 11 will perform a full licence
> verification pass and add the full text of each licence where required by its terms.
