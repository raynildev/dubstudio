# DubStudio

DubStudio is an early foundation for a free, self-hosted multilingual dubbing studio. The goal is to preserve timing, background sound and speaker expression using authorized voice references. The design supports replaceable local models, a CPU path, optional GPU acceleration and editable, resumable projects. No paid API, subscription or artificial minute limit is planned.

**A1 prepares audio locally.** Import one recording per project, inspect its tracks and run a durable CPU job to extract audio and create a 16 kHz mono analysis WAV. Speech recognition, translation, synthesis and video export remain future stages. No weights or sample outputs are bundled. Kaggle is optional research only. The web client is the first interface. Desktop and mobile support are roadmap items.

## Inspect a machine without installing dependencies

Run commands at the repository root with Python 3.12.

```sh
python3 -m packages.engine.system
python3 -m unittest discover -s tests -p 'test_[fg]*.py' -v
```

The report checks CPU affinity, host memory on Linux, the current filesystem, FFmpeg and FFprobe on PATH, and the CUDA driver. Null means unavailable or unverified. A CUDA device is a candidate until the model runtime is tested. Non-CUDA acceleration and container quotas are outside this probe.

## Verified Linux setup

Use Bash at the repository root, Python 3.12, Node 24 with npm, and local FFmpeg/FFprobe with the seekable fd protocol (tested on Ubuntu 24.04 with FFmpeg 6.1.1). The A1 worker targets Linux. See [environment and tool versions](docs/dependencies.md) for the Ubuntu setup without system-wide changes. Docker is optional. The system check also runs without media tools, but integration tests require both executables.

Create a clean virtual environment. On Ubuntu without ensurepip, use the fallback below instead of the first line.

```sh
python3 -m venv .venv
```

Fallback for a machine with system pip supporting --python

```sh
python3 -m venv --without-pip .venv
python3 -m pip --python .venv install pip==26.3.1
```

Then install and verify the complete development environment. The shell helper keeps the browser, temporary files and package caches in the project. It prepends local tools to PATH for this shell.

```sh
source scripts/local-env.sh
python -m pip install -r tests/requirements.txt -c tests/constraints.txt
python -m pip check
python -m playwright install --only-shell chromium
python -m unittest discover -s tests -v
(cd apps/web && npm ci --ignore-scripts && npm test && npm run build)
python tests/integration.py
```

The Linux integration suite starts real Uvicorn and Vite preview processes on temporary loopback ports, opens the production build in headless Chromium at desktop and mobile sizes and stops both servers. Set DUBSTUDIO_SCREENSHOTS=1 to save local screenshots under .local/check. The separate [CI workflow](.github/workflows/ci.yml) installs system packages on a disposable GitHub runner only.

## Interactive development

On a development machine with free loopback ports run the API and web server in separate terminals at the repository root.

```sh
source scripts/local-env.sh
python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

```sh
source scripts/local-env.sh
cd apps/web
npm run dev -- --port 5173
```

For processing, start a separate worker from the repository root. It takes one job at a time. Use the same configuration in both terminals. Ctrl+C requests shutdown. Append --once to claim at most one available job.

~~~sh
source scripts/local-env.sh
python -m packages.engine.worker
~~~

Open **Projects → Create project**, choose a recording that you have permission to process and select **Prepare audio**. Check Jobs for status and System for worker availability. The original is read-only. The extracted PCM24 WAV and the analysis PCM16 WAV are stored privately under `storage/projects/<project-id>/artifacts` using the artifact IDs returned by the API. No file download route is exposed. Keep the storage directory on a local filesystem and outside the web root. See [A1 limits and recovery](docs/a1-report.md).

Open the [local dashboard](http://127.0.0.1:5173). For a different API port, change the Uvicorn port and set DUBSTUDIO_API_PORT in the web terminal to match. Keep both servers on loopback on a trusted single-user machine. Do not proxy them to the Internet. There is no authentication. Use a dedicated unprivileged account. Diagnostics work independently of the worker and GPU. The health stage stays at A0 for compatibility.

| Route | Purpose |
| --- | --- |
| GET /health | Liveness only. Returns `{"service":"dubstudio","stage":"A0","status":"ok"}` |
| GET /api/system | Read-only inventory for the dashboard. Missing tools do not break liveness |
| GET /api/queue | Fresh worker count, concurrent slots, job counts and upload limit |
| GET, POST /api/projects | List projects or create one with a JSON name |
| GET /api/projects/{id} | Project summary |
| GET, POST /api/projects/{id}/media | Read metadata or stream a binary source |
| POST /api/projects/{id}/jobs | Enqueue audio preparation |
| GET /api/jobs | Optional project_id filter |
| GET /api/jobs/{id} | Steps, progress, attempts, errors and artifact metadata |
| POST /api/jobs/{id}/cancel or /retry | Cancel an active job or retry a failure |
| GET /api/projects/{id}/artifacts/{key} | Project-scoped metadata for a completed artifact |

Send X-DubStudio with value 1 for POST requests. Upload raw application/octet-stream with a URL-encoded basename in X-Filename. Use an empty JSON object for job commands. Timestamps are Unix seconds. The header guards browser requests and supplies no authentication.

## Repository guide

- [A1 acceptance report](docs/a1-report.md)

- [API](apps/api) and [web app](apps/web)
- [Engine contracts](packages/engine/contracts.py) and [capability probes](packages/engine/system.py)
- [Architecture and recovery](docs/architecture.md), [model and project research](docs/research.md), [A0–A9 roadmap](docs/roadmap.md)
- [Voice consent, privacy and media safety](docs/safety.md), [Kaggle research](research/kaggle/README.md)
- [A0 review](docs/a0-report.md), [GitHub checks](docs/github.md), [contributor rules](AGENTS.md)
- [A0.2 GPU validation report](docs/a0.2-report.md), [optional isolated CLI and offline tests](research/kaggle/README.md)
- [A0.1 integration report](docs/a0.1-report.md), [Kaggle mobile instructions in Turkish](research/kaggle/TELEFON.md)

## License

Original DubStudio source code is licensed under [Apache-2.0](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) and the [model license register](docs/model-licenses.md). The project license grants no rights to third-party weights, media or voices. No models are bundled.
