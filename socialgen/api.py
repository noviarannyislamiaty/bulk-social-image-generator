"""FastAPI app: POST /render returns a PNG for one row.

    uvicorn socialgen.api:app --port 8000
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .captions import offline_caption
from .data import enrich
from .render import Renderer
from .sizes import SIZES
from .template import TemplateError, load_template, validate_template

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = Path(os.environ.get("SOCIALGEN_TEMPLATES", ROOT / "templates"))
ASSET_DIR = Path(os.environ.get("SOCIALGEN_ASSETS", ROOT / "data"))

app = FastAPI(title="Bulk Social Image Generator", version="1.0.0")


class RenderRequest(BaseModel):
    template: str | None = Field(None, description="name of a template in templates/ (without .json)")
    template_spec: dict | None = Field(None, description="inline template JSON (overrides 'template')")
    row: dict = Field(default_factory=dict)
    size: str = "post"


def _templates() -> dict[str, Path]:
    return {p.stem: p for p in sorted(TEMPLATE_DIR.glob("*.json"))}


@app.get("/health")
def health():
    return {"status": "ok", "sizes": sorted(SIZES), "templates": sorted(_templates())}


@app.get("/templates")
def templates():
    return {"templates": sorted(_templates())}


@app.post("/render")
def render_png(req: RenderRequest, report: bool = Query(False, description="return JSON issues instead of PNG")):
    if req.size not in SIZES:
        raise HTTPException(422, f"unknown size '{req.size}'")
    try:
        if req.template_spec is not None:
            tpl = validate_template(req.template_spec)
        else:
            paths = _templates()
            if not req.template or req.template not in paths:
                raise HTTPException(404, f"template not found: {req.template!r}")
            tpl = load_template(paths[req.template])
    except TemplateError as e:
        raise HTTPException(422, str(e)) from None
    row = enrich(req.row)
    res = Renderer(tpl, ASSET_DIR).render(row, req.size)
    issues = [i.to_dict() for i in res.issues]
    if report:
        return {"size": req.size, "issues": issues, "layers": res.layers, "caption": offline_caption(row)}
    buf = io.BytesIO()
    res.image.save(buf, format="PNG")
    codes = sorted({i["code"] for i in issues})
    return Response(buf.getvalue(), media_type="image/png",
                    headers={"X-Issue-Count": str(len(issues)), "X-Issue-Codes": json.dumps(codes)})
