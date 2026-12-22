# Optional personal experiments on Kaggle

[Telefondan içe aktarma ve kontrol](TELEFON.md)

The [Kaggle terms](https://www.kaggle.com/terms) listed the [22 June 2025 version](https://www.kaggle.com/terms/en/20250622) as active at review. They restrict use to internal personal non-commercial purposes and exclude work for someone else's benefit. Recheck the active version, [notebook policies](https://www.kaggle.com/docs/notebooks), data rights and account limits before each session. If an experiment would serve a customer, company or another party, or permission is unclear, use independently authorized compute. Open source alone does not establish eligibility.

No hosting, public endpoint, tunnel, commercial jobs, continuous service, remote production worker, keep-alive or limit circumvention. GPU models, session length, quota and disk space may vary. The [image repository](https://github.com/Kaggle/docker-python) documents separate CPU and GPU images. No Kaggle connection is required for the product.

1. Open a private notebook with Internet disabled. Do not attach personal recordings, credentials, consent records or private project files.
2. Import [00_environment](00_environment.ipynb). Inspect disk, Python, FFmpeg, FFprobe, Torch and CUDA information. On Kaggle the last cell also times CPU FP32 and checks each visible CUDA device at FP32 and FP16. Missing Torch or no CUDA leaves those metrics unavailable.
3. Use [01_benchmark](01_benchmark.ipynb) separately with a vetted local stage callable and a properly licensed, non-personal fixture. The template does no inference by itself. Consume lazy iterators, time cold and warm runs separately, keep batch and segment lengths fixed and synchronize actual GPU work. Pass torch.cuda for PyTorch on the default GPU. [PyTorch peak allocation](https://docs.pytorch.org/docs/stable/notes/cuda.html#cuda-memory-management) omits other allocators, including CTranslate2. Sample total GPU and process RSS separately.
4. Keep only anonymized metrics. Record model and code revision, license, settings, precision, dataset version, language/dialect, duration, device, repetitions, errors, wall time, real-time factor (seconds divided by input seconds), peak RSS, VRAM and disk delta. Clear all notebook output before version control. No automatic upload or publishing.

For speech measure WER and CER with documented normalization, speaker DER with overlap/collar policy, and median/p95 alignment errors. Test all six translation directions with terminology review and chrF. Use listener ratings for expression, intelligibility, speaker similarity and music leakage. Measure absolute timing drift, loudness, clipping and lip quality separately. Include short, noisy, mixed-language, overlapping and long samples. Report failures and per-language results alongside any aggregates.

## Isolated CLI for personal experiments

Run from the repository root. This environment is separate from the application, tests and GitHub Actions. Python 3.12 and pip with `--python` support are sufficient. Use the [official CLI](https://github.com/Kaggle/kaggle-cli), [pinned release](https://pypi.org/project/kaggle/2.2.6/) and [authentication instructions](https://github.com/Kaggle/kaggle-cli/blob/main/skills/references/auth.md).

```sh
umask 077
python3 -m venv --without-pip .local/kaggle/venv
python3 -m pip --python .local/kaggle/venv install --no-cache-dir --index-url https://pypi.org/simple pip==26.3.1
.local/kaggle/venv/bin/python -m pip install --no-cache-dir --index-url https://pypi.org/simple -r research/kaggle/requirements.txt
.local/kaggle/venv/bin/python -m pip check
cli=./scripts/kaggle-local.sh
"$cli" --version
"$cli" auth login --no-launch-browser
"$cli" quota --format json
```

Review the requested OAuth scope in your own browser. Enter the verification code only into the originating terminal. The wrapper isolates HOME and KAGGLE_CONFIG_DIR, clears ambient credentials and sets a private umask. Keep the directory `.local/kaggle/home/.kaggle` at 0700 and credentials at 0600. Avoid debug traces and access token printing. If OAuth is unavailable, the CLI can read a Kaggle API token from `access_token` in that directory. Use a trusted private editor and never put its value in shell commands. The CLI also supports an environment token and legacy credentials, but this wrapper intentionally ignores environment credentials. Never configure CI secrets for this experiment.

## Prepare, review and run once

[Notebook commands](https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md) and [metadata reference](https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels_metadata.md). Check the account, terms, remaining quota and selectable accelerators in the editor first. Review the source and check ownership and version of any existing notebook before pushing. A push can update an existing slug. Stop on a collision or unexpected visibility. The preparation step refuses to reuse a directory. Move a previous staging folder to a private archive before preparing a new version.

```sh
cli=./scripts/kaggle-local.sh
read -r -p 'Kaggle username: ' owner
ref="$owner/dubstudio-gpu-environment"
"$cli" kernels list --mine --search "DubStudio GPU Environment"
python3 research/kaggle/prepare.py 00_environment "$owner"
stage=.local/kaggle/00_environment
```

Only the reviewed notebook and generated metadata belong in that directory. Optionally save without execution using `"$cli" kernels push -p "$stage" --no-run` and check Private, Internet off, and no inputs in the editor. A completed quick save can include an HTML conversion log. It gives no evidence of a GPU. The following separate command consumes compute. Use it only when ready. Omit the accelerator flag to request the default GPU through metadata. A 300-second request limits session duration subject to platform scheduling.

```sh
"$cli" kernels push -p "$stage" --timeout 300 --accelerator NvidiaTeslaT4
read -r -p 'Returned version number: ' version
"$cli" kernels status "$ref/$version"
```

After completion, download into a new private directory. CLI output may include logs even with a filename filter. Keep all downloads local. Run the summarizer only on the expected generated JSON.

```sh
umask 077
out=$(mktemp -d .local/kaggle/run.XXXXXXXX)
"$cli" kernels output "$ref/$version" -p "$out" --file-pattern '^dubstudio-gpu-benchmark\.json$' -q
python3 research/kaggle/report.py "$out/dubstudio-gpu-benchmark.json" > "$out/summary.json"
"$cli" quota --format json
```

The optional second argument to `report.py` is a local JSON Lines observation file. Each row holds an `event` and a numeric `unix` timestamp in seconds. Record submit, response, optional QUEUED samples, RUNNING samples and COMPLETE in order. Omit the file when observations are unavailable. Never treat polling intervals as exact queue or billable time. Review the allowlisted summary locally before sharing.

The timed operation uses 1024 × 1024 square matrices with seeded values in {−1, 0, 1}. CPU FP32 supplies the reference. Each device gets one warm-up and five measured multiplications per precision. Timings include CUDA synchronization and exclude transfers. Integer partial sums fit exactly in FP16. A successful check requires zero maximum absolute error. Free VRAM is a CUDA snapshot after initialization. Peak allocation and reservation refer only to PyTorch. Neither throughput nor memory predicts a model's requirements.

For offline checks use the application test environment and run `python -m unittest discover -s tests -v`. CI never authenticates or runs a hosted notebook.
