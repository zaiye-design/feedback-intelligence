"""CSV import preview / commit / batch history endpoints."""

from __future__ import annotations

import hashlib
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Path as PathParam, Query, UploadFile
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.errors import ApiError
from app.models import ImportBatch
from app.schemas import (
    CommitRequest,
    CommitResponse,
    ImportBatchDetail,
    ImportBatchListResponse,
    ImportBatchOut,
    Pagination,
    PreviewResponse,
)
from app.services import csv_import

router = APIRouter(tags=["import"])
settings = get_settings()

MAX_PREVIEW_SIZE = settings.max_upload_bytes


@router.post("/import/preview", response_model=PreviewResponse, summary="CSV 导入预览")
async def preview_import(
    file: UploadFile = File(..., description="CSV 文件"),
    source_name: str | None = Form(None),
    db: Session = Depends(get_db),
) -> PreviewResponse:
    filename = Path(file.filename or "upload.csv").name
    if not filename.lower().endswith((".csv", ".txt")):
        raise ApiError("unsupported_file_type", "仅支持 .csv 格式的文件", 415)

    data = await file.read(MAX_PREVIEW_SIZE + 1)
    await file.close()
    if len(data) > MAX_PREVIEW_SIZE:
        raise ApiError(
            "file_too_large",
            f"文件超过 {MAX_PREVIEW_SIZE // (1024 * 1024)} MB 限制",
            413,
        )
    if not data.strip():
        raise ApiError("empty_file", "上传的文件为空", 422)

    if source_name is not None:
        source_name = source_name.strip()[:128] or None
    return csv_import.build_preview(db, data, filename, source_name)


@router.post("/import/commit", response_model=CommitResponse, summary="执行正式导入")
def commit_import(payload: CommitRequest, db: Session = Depends(get_db)) -> CommitResponse:
    return csv_import.commit_import(
        db,
        preview_id=payload.preview_id,
        source_name=payload.source_name,
        skip_invalid=payload.skip_invalid,
        skip_duplicates=payload.skip_duplicates,
    )


@router.get("/import/batches", response_model=ImportBatchListResponse, summary="导入批次列表")
def list_batches(
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> ImportBatchListResponse:
    total = db.scalar(select(func.count()).select_from(ImportBatch)) or 0
    batches = db.scalars(
        select(ImportBatch)
        .order_by(desc(ImportBatch.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    total_pages = max((total + page_size - 1) // page_size, 0) if total else 0
    return ImportBatchListResponse(
        items=[ImportBatchOut.model_validate(b) for b in batches],
        pagination=Pagination(
            page=page, page_size=page_size, total=total, total_pages=total_pages
        ),
    )


@router.get(
    "/import/batches/{batch_id}", response_model=ImportBatchDetail, summary="导入批次详情"
)
def get_batch(batch_id: int = PathParam(..., ge=1), db: Session = Depends(get_db)) -> ImportBatchDetail:
    batch = db.get(ImportBatch, batch_id)
    if batch is None:
        raise ApiError("batch_not_found", "导入批次不存在", 404)
    return ImportBatchDetail.model_validate(batch)


@router.get("/import/health", summary="导入模块自检")
def import_health() -> dict:
    staging = settings.staging_dir
    writable = True
    probe = staging / ".probe"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError:
        writable = False
    return {
        "staging_dir": str(staging),
        "staging_writable": writable,
        "max_upload_mb": MAX_PREVIEW_SIZE // (1024 * 1024),
        "pending_files": len(list(staging.glob("*.csv"))),
        "ttl_minutes": settings.staging_ttl_minutes,
    }


_ = hashlib
