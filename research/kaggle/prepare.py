"""Prepare a two-file upload locally. Never contact Kaggle or read credentials."""
import argparse
import json
import re
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
STAGING = SOURCE.parents[1] / ".local/kaggle"
NOTEBOOKS = {"00_environment": "DubStudio GPU Environment", "01_benchmark": "DubStudio Stage Benchmark"}


def prepare(name, owner):
    if name not in NOTEBOOKS or not re.fullmatch(r"[a-z0-9_]{3,50}", owner):
        raise ValueError("Check the notebook name and Kaggle username")
    meta = json.loads((SOURCE / f"{name}.example.json").read_text())
    title = NOTEBOOKS[name]
    slug = title.lower().replace(" ", "-")
    expected = dict(id=f"YOUR_USERNAME/{slug}", title=title, code_file=f"{name}.ipynb",
                    language="python", kernel_type="notebook", is_private=True,
                    enable_gpu=name == "00_environment", enable_tpu=False, enable_internet=False,
                    dataset_sources=[], competition_sources=[], kernel_sources=[], model_sources=[])
    if name == "00_environment":
        expected["docker_image_pinning_type"] = "latest"
    if json.dumps(meta, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("Unexpected metadata. Review privacy, accelerators and sources")
    meta["id"] = f"{owner}/{slug}"
    code = (SOURCE / meta["code_file"]).read_text()
    notebook = json.loads(code)
    if any(c.get("outputs") or c.get("execution_count") is not None or c.get("attachments")
           for c in notebook["cells"]):
        raise ValueError("Clear outputs, execution counts and attachments first")
    folder = STAGING / name
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    (folder / meta["code_file"]).write_text(code)
    (folder / "kernel-metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=NOTEBOOKS)
    parser.add_argument("owner")
    args = parser.parse_args()
    print(prepare(args.name, args.owner))
