# LEARN.md — Karaoke Forge for the Java/Spring Developer

> This file is written for someone with a strong Java/Spring Boot background who is
> newer to Python async, FastAPI, FFmpeg, and audio ML.  Spring analogies are used
> where they genuinely help.  Last updated: **Phase 0**.

---

## 1. How Python packaging works (vs Maven/Gradle)

| Java | Python |
|------|--------|
| `pom.xml` / `build.gradle` | `pyproject.toml` |
| `mvn install` | `pip install -e .` |
| `src/main/java/` | `karaoke/` |
| `src/test/java/` | `tests/` |
| JAR | wheel (`.whl`) |
| `@SpringBootApplication` entry point | `[project.scripts]` in `pyproject.toml` |

`pip install -e .` installs the package in **editable** mode (like `mvn install -DskipTests`
but changes to source files are reflected immediately without reinstalling).

---

## 2. Configuration (`config.py` ≈ `@ConfigurationProperties` + `application.yml`)

```python
# Java equivalent:
# @ConfigurationProperties(prefix = "karaoke")
# public class KaraokeProperties { private String jobsDir = "jobs"; ... }

class Settings(BaseSettings):
    jobs_dir: Path = Field(default=Path("jobs"))
    # KARAOKE_JOBS_DIR=/mnt/data overrides at runtime (like spring.datasource.url)
```

`get_settings()` with `@lru_cache` is the **singleton bean** pattern:
```python
@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
```

In tests, call `get_settings.cache_clear()` before patching env vars — this is the
equivalent of `@MockBean` + Spring test context reset.

---

## 3. The job queue (`jobs/` ≈ `@Async` + persistent queue)

| Spring | Karaoke Forge |
|--------|---------------|
| `@Async` + `ThreadPoolTaskExecutor` | RQ worker (`rq worker`) |
| `@Scheduled` / `@Async` | RQ job function in `jobs/worker.py` |
| In-memory queue (`LinkedBlockingQueue`) | Redis Queue (persists across restarts) |
| `Future<T>` | RQ `Job` object (poll via `GET /jobs/{id}`) |
| `@RestController` returning `CompletableFuture` | FastAPI `async def` route returning job ID |

The key difference: in Spring, `@Async` methods share the JVM process.  In Karaoke Forge,
the **worker is a separate process** (`rq worker karaoke`).  It picks jobs from Redis,
runs them, and writes results to disk.  The API process only reads state.json.

This separation means:
- A worker crash does not take down the API.
- Worker concurrency = 1 per GPU (no two jobs fight over VRAM).
- State survives worker restarts because it is in state.json (not in-memory).

---

## 4. Atomic state.json (≈ transactional DB write, but file-based)

```python
# Atomic write: write to .tmp, then rename.
# os.replace() is atomic on POSIX (rename syscall).
# This is the equivalent of a database transaction:
# the reader either sees the old file or the new file, never a half-written one.

tmp = state_path.with_suffix(".tmp")
tmp.write_text(json.dumps(state), encoding="utf-8")
os.replace(tmp, state_path)   # atomic rename
```

This is explicitly **not** using `open(state_path, 'w')` which would leave a
zero-byte file visible to readers during the write.

---

## 5. FFmpeg subprocess calls (never `shell=True`)

```python
# WRONG (shell injection risk):
subprocess.run(f"ffmpeg -i {user_filename} output.wav", shell=True)

# CORRECT:
subprocess.run(
    ["ffmpeg", "-i", "input.mp3", "-ar", "44100", "audio.wav"],
    shell=False,
    capture_output=True,
    timeout=120,
    check=True,
)
```

The uploaded file is always saved as `input.<ext>` (a generated name) inside the job
directory.  The original filename is stored in state.json for display only and never
appears in subprocess argument lists.  This is the equivalent of using
`PreparedStatement` instead of string concatenation in JDBC.

---

## 6. Stage modules (≈ `@Service` classes)

Each `stages/*.py` is an independent service:
- Takes well-typed inputs (paths + domain objects).
- Produces artifacts on disk and returns domain objects.
- Has no knowledge of HTTP, RQ, or other stages.
- Is idempotent: if output artifacts already exist, the stage returns early.

```python
# stages/separation.py (simplified)
def run_separation(job_dir: Path, settings: Settings) -> tuple[Path, Path]:
    vocals_path = job_dir / "vocals.wav"
    if vocals_path.exists():
        return vocals_path, job_dir / "instrumental.wav"   # idempotent

    model = load_demucs(settings.separator_model)
    # ... run separation ...
    del model; torch.cuda.empty_cache()   # free GPU memory immediately
    return vocals_path, instrumental_path
```

---

## 7. "If X breaks, look at Y" — debugging index

| Symptom | Where to look |
|---------|---------------|
| Text renders as boxes or the wrong font | `fontsdir` setting in `config.py`; font self-check in `stages/render.py` (Phase 7) |
| Highlight drifts late in a line | `\kf` computation in `stages/subtitles.py` — verify absolute-time formula (ADR-05) |
| Words highlighted at the wrong time | `alignment.json` — check `score` values; did lyrics match the audio? |
| CUDA out-of-memory | Reduce `KARAOKE_SEPARATOR_BATCH_SIZE`; check that the previous stage freed the model |
| Job stuck in "running" after worker restart | `state.json` — is `stages_completed` missing the last finished stage? See resume logic in `pipeline.py` |
| Romanized spelling looks wrong | `stages/transliteration.py` and the override map in state.json |
| First run fails to download models | `models_registry.py` — check network; see `ModelDownloadError` message for instructions |
| `karaoke --help` ImportError | Check `pip install -e ".[dev]"` completed; check Python 3.11+ |
| FFmpeg not found | `which ffmpeg`; install via brew/apt; ensure it is in PATH |
| Redis connection refused | `redis-server` running? Check `KARAOKE_REDIS_URL` |
| ASS file looks correct but video has no subtitles | FFmpeg `ass` filter requires `fontsdir`; check the render command in `stages/render.py` |

---

## 8. One fully-worked job walkthrough (Phase 7+)

_This section will be populated in Phase 7 with real file paths and function names
from the implemented pipeline._

**Preview of the flow:**
1. `POST /jobs` → `api/routes_jobs.py::create_job()` → saves upload as `jobs/<uuid>/input.mp3`
2. Enqueues RQ job → `jobs/queue.py::enqueue_job()`
3. Worker picks up → `jobs/worker.py::run_job()` → calls `pipeline.py::run_pipeline()`
4. `pipeline.py` calls each stage in order, writing artifacts and updating `state.json`
5. Progress events flow: worker → Redis pub/sub → `GET /jobs/{id}/events` SSE → browser
6. Done: `jobs/<uuid>/song_karaoke.mp4` available via `GET /jobs/{id}/download`

---

## 9. Key Python idioms for Java developers

| Java | Python |
|------|--------|
| `Optional<T>` | `T \| None` or `Optional[T]` from `typing` |
| `List<T>` | `list[T]` |
| `Map<K,V>` | `dict[K, V]` |
| `instanceof` | `isinstance(x, SomeClass)` |
| `@Override` | No annotation needed; duck typing |
| `final` field | `frozen=True` on `@dataclass` |
| `enum` | `class MyEnum(str, Enum)` |
| `try-with-resources` | `with` statement |
| `@Slf4j` | `logger = logging.getLogger(__name__)` |
| Checked exceptions | No checked exceptions; raise explicitly |
| `record` (Java 16+) | `@dataclass(frozen=True)` |
