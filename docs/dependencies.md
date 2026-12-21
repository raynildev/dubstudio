# A0.1 dependencies

The verified host is Ubuntu 24.04.5 x86_64 with Python 3.12.3, system pip 24.0, Node 24.23.0, npm 11.21.3 and Git 2.43.0. Everything added for DubStudio resides under the project directory. Docker would add a daemon, storage and networking overhead to a local API plus a static build. No container runtime was installed.

| Component | Verified version and provenance |
|---|---|
| API | FastAPI 0.128.0, Uvicorn 0.40.0, HTTPX 0.28.1 from PyPI. Local pip 26.3.1. [Exact Python dependency versions](../tests/constraints.txt) including Starlette, Pydantic and test dependencies. |
| Web | React and React DOM 19.3.1, TypeScript 5.9.3, Vite 8.4.2. [npm lock with integrity hashes](../apps/web/package-lock.json). |
| Browser | Playwright for Python 1.65.3, [Chromium Headless Shell](https://playwright.dev/python/docs/browsers) 159.0.8154.6 build 1255 and Playwright's private FFmpeg helper build 1013. [Linked Ubuntu libraries](ubuntu-browser-packages.txt) were already installed. |
| Notebook validation | nbformat 5.11.1 from PyPI. Torch is deliberately absent from the local environment. |
| Media | Ubuntu Noble ffmpeg and ffprobe 6.1.1-3ubuntu5, Debian package epoch 7. [Local extracted packages](ubuntu-media-packages.txt). The 106 archives matched SHA-256 metadata in the trusted Ubuntu APT indexes. This list depends on the base image. |
| Publishing | [GitHub CLI v2.108.0](https://github.com/cli/cli/releases/tag/v2.108.0) Linux amd64. The release archive matched the GitHub API digest. |

## Ubuntu media setup

If ffmpeg and ffprobe are already available, verify their versions. On this Ubuntu host the package manager was used in download-only mode with its existing signed indexes. For the same starting environment, in an empty project-local cache run these commands from the repository root. Review the simulation first. Stop if the host would require upgrades or removals. Never remove the download-only flag on a shared host. APT may warn that its _apt user cannot access a root-owned private directory. Do not relax directory permissions or disable signature checks.

```sh
source scripts/local-env.sh
apt-get -s --no-install-recommends install ffmpeg
mkdir -p .local/debs/partial .local/ffmpeg .local/bin
apt-get -o Dir::Cache::archives="$PWD/.local/debs" -o Dir::Cache::pkgcache="" \
  -o Dir::Cache::srcpkgcache="" -o Dir::Log="$PWD/.local" \
  --download-only --no-install-recommends -y install ffmpeg
for package in .local/debs/*.deb; do
  dpkg-deb -x "$package" .local/ffmpeg || exit 1
done
install -m 755 scripts/ubuntu-media-wrapper .local/bin/ffmpeg
install -m 755 scripts/ubuntu-media-wrapper .local/bin/ffprobe
ffmpeg -version
ffprobe -version
```

The wrapper scopes the library search path to the child process. No system registrations, package post-install scripts, reverse proxy changes or persistent listeners are needed. These commands target Ubuntu amd64. Recheck patches before processing untrusted content.

## Optional GitHub CLI for a clean Ubuntu amd64 environment

```sh
mkdir -p .local/downloads .local/bin
curl -fLsS https://github.com/cli/cli/releases/download/v2.108.0/gh_2.108.0_linux_amd64.tar.gz -o .local/downloads/gh.tgz
echo '09e70fd99387e52be0194131aafbac111d3404970ccc0a936f77654bba5f691e  .local/downloads/gh.tgz' | sha256sum -c - &&
  tar --no-same-owner -xzf .local/downloads/gh.tgz --strip-components=1 -C .local gh_2.108.0_linux_amd64/bin/gh gh_2.108.0_linux_amd64/LICENSE
.local/bin/gh version
```

See the [private repository procedure](github.md) before authenticating. Never include .local in archives or commits.
