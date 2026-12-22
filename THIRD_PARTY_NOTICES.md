# Third-party notices

The [Apache-2.0 license](LICENSE) applies to original DubStudio code. Third-party projects retain their own copyrights, licenses, patent conditions and notices. The source package excludes installed Python wheels, npm modules, native programs, browsers and model weights.

## Browser bundle

React, React DOM and Scheduler are copyright Meta Platforms, Inc. and affiliates, distributed under MIT. The three installed packages carry the same [full notice](apps/web/public/react-LICENSE.txt), copied into the web distribution during the build. Keep that file with deployed assets.

The npm [lock file](apps/web/package-lock.json) records package versions, integrity and SPDX data. Build dependencies include Vite (MIT), TypeScript (Apache-2.0), Lightning CSS (MPL-2.0), picocolors (ISC) and source-map-js (BSD-3-Clause). Check platform-specific packages before redistributing tools.

## Python packages

[Versions](tests/constraints.txt) and installed package metadata identify the applicable terms. Preserve each original license and attribution if distributing the corresponding packages.

| License | Packages |
|---|---|
| MIT | FastAPI, Pydantic, pydantic-core, annotated-doc, annotated-types, typing-inspection, anyio, attrs, h11, httpcore, jsonschema, jsonschema-specifications, platformdirs, referencing, rpds-py |
| BSD-3-Clause | Starlette, Uvicorn, HTTPX, Click, idna, fastjsonschema, jupyter-core, nbformat, traitlets |
| PSF-2.0 | typing-extensions |
| MIT and PSF-2.0 | greenlet |
| MPL-2.0 | certifi |
| Apache-2.0 | Playwright |

## External tools and research

- [FFmpeg](https://ffmpeg.org/legal.html) is a separate executable. Ubuntu's build includes GPL components. Preserve the actual build's license and source obligations if packaging it. Codec patent review is separate.
- GitHub CLI (MIT), Chromium and its bundled components, Playwright's media helper, Python and Node.js are external development tools. Their distributions include additional notices. No native tool is shipped here.
- The optional [Kaggle CLI](https://github.com/Kaggle/kaggle-cli) and [kagglesdk](https://pypi.org/project/kagglesdk/) are separately installed Apache-2.0 research tools. Service terms apply independently. No Kaggle binaries, images or credentials are bundled.
- The [model inventory](docs/model-licenses.md) is separate. Do not infer rights to weights from adapter source licenses. Review dataset, output, attribution and consent conditions separately.
- Research links identify upstream projects and authors. No competitor code or AI outputs are included.
