"""Render the *current* PPTX to PDF/PNG with a real engine.

No synthetic previews: if the renderer is unavailable, report not_produced.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_dir, read_json, sha256_file, write_json  # noqa: E402

try:
    import pymupdf as fitz  # type: ignore
except Exception:
    try:
        import fitz  # type: ignore
    except Exception:
        fitz = None


def find_renderer(template: str) -> tuple[str | None, str]:
    if template:
        return template, "env:OFFICE_RENDERER_CMD"
    env_bin = os.environ.get("OFFICE_RENDERER", "")
    if env_bin and shutil.which(env_bin):
        return env_bin, "env:OFFICE_RENDERER"
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found, f"which:{name}"
    return None, "none"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--renderer-cmd", default=os.environ.get("OFFICE_RENDERER_CMD", ""))
    args = ap.parse_args()

    output = ensure_dir(args.output)
    preview_dir = ensure_dir(output / "previews")
    pptx = Path(args.pptx)
    report: dict = {
        "status": "not_produced",
        "source_pptx": str(pptx),
        "source_pptx_sha256": sha256_file(pptx) if pptx.exists() else None,
        "pdf": None, "previews": [], "engine": None,
        "visual_review": "required",
        "changes": [],
    }
    if not pptx.exists():
        report["reason"] = "pptx_missing"
        write_json(output / "render_report.json", report)
        print(json.dumps({"status": "not_produced", "reason": "pptx_missing"}, ensure_ascii=False))
        return 2

    # Remove stale previews before attempting a new render.
    for old in preview_dir.glob("slide-*.png"):
        try:
            old.unlink()
        except OSError:
            pass
    old_pdf = output / "deck.pdf"
    if old_pdf.exists():
        try:
            old_pdf.unlink()
        except OSError:
            pass

    renderer, origin = find_renderer(args.renderer_cmd)
    report["engine"] = origin
    if not renderer:
        report["reason"] = "office_renderer_unavailable"
        report["detail"] = "No LibreOffice/soffice or OFFICE_RENDERER_CMD; no fake PDF/PNG was created."
        report["changes"] = [{"action": "render_preview",
                              "detail": "office renderer unavailable; no preview fabricated"}]
        write_json(output / "render_report.json", report)
        print(json.dumps({"status": "not_produced", "reason": report["reason"]}, ensure_ascii=False))
        return 1

    cmd = (renderer.replace("{input}", str(pptx)).replace("{output_dir}", str(output))
           if "{" in renderer else f'"{renderer}" --headless --convert-to pdf --outdir "{output}" "{pptx}"')
    try:
        proc = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=150)
        if proc.returncode != 0:
            report["reason"] = "renderer_failed"
            report["detail"] = (proc.stderr or proc.stdout or "")[-500:]
            write_json(output / "render_report.json", report)
            print(json.dumps({"status": "not_produced", "reason": "renderer_failed"}, ensure_ascii=False))
            return 1
    except Exception as exc:
        report["reason"] = "renderer_exception"
        report["detail"] = type(exc).__name__
        write_json(output / "render_report.json", report)
        print(json.dumps({"status": "not_produced", "reason": "renderer_exception"}, ensure_ascii=False))
        return 1

    if not old_pdf.exists():
        report["reason"] = "pdf_not_created"
        write_json(output / "render_report.json", report)
        print(json.dumps({"status": "not_produced", "reason": "pdf_not_created"}, ensure_ascii=False))
        return 1

    report["pdf"] = old_pdf.name
    report["pdf_sha256"] = sha256_file(old_pdf)
    if fitz is None:
        report["reason"] = "png_renderer_unavailable"
        report["status"] = "partial"
        write_json(output / "render_report.json", report)
        print(json.dumps({"status": "partial", "reason": "png_renderer_unavailable"}, ensure_ascii=False))
        return 1

    try:
        doc = fitz.open(str(old_pdf))
        for i in range(len(doc)):
            pix = doc[i].get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            name = f"slide-{i + 1:02d}.png"
            pix.save(str(preview_dir / name))
            report["previews"].append(f"previews/{name}")
        report["page_count"] = len(doc)
    except Exception as exc:
        report["reason"] = "png_render_failed"
        report["detail"] = type(exc).__name__
        report["status"] = "partial"
        write_json(output / "render_report.json", report)
        print(json.dumps({"status": "partial", "reason": "png_render_failed"}, ensure_ascii=False))
        return 1

    build = read_json(output / "build_report.json", {}) or {}
    report["slide_count_expected"] = build.get("slides")
    report["status"] = "passed" if (build.get("slides") in (None, report["page_count"])) else "partial"
    if report["status"] != "passed":
        report["reason"] = "page_count_mismatch"
    write_json(output / "render_report.json", report)
    print(json.dumps({"status": report["status"], "pages": report["page_count"],
                      "previews": len(report["previews"])}, ensure_ascii=False))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
