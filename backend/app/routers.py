"""API router for AccessPilot."""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from .analysis import Analysis
from .assistant import Assistant
from .config import Settings
from .jobstore import JobStore
from .state import AppState
from .models import (
    AssistantRequest,
    AssistantResponse,
    DocumentKind,
    Report,
)
from .report import to_html, to_json
from .storage import JobStorage, new_job_id

router = APIRouter(prefix="/api")

_EXT_TO_KIND = {
    ".pdf": DocumentKind.PDF,
    ".docx": DocumentKind.DOCX,
    ".pptx": DocumentKind.PPTX,
}


def get_state(request: Request) -> AppState:
    """Access the app-level singletons via the request's app instance."""
    return request.app.state


def get_store(state: AppState = Depends(get_state)) -> JobStore:
    return state.store


def get_assistant(state: AppState = Depends(get_state)) -> Assistant:
    return state.assistant


def get_settings(state: AppState = Depends(get_state)) -> Settings:
    return state.settings


def _detect_kind(filename: str) -> DocumentKind | None:
    lower = filename.lower()
    for ext, kind in _EXT_TO_KIND.items():
        if lower.endswith(ext):
            return kind
    return None


_MAGIC_BYTES: dict[DocumentKind, bytes] = {
    DocumentKind.PDF: b"%PDF",
    # DOCX and PPTX are ZIP containers.
    DocumentKind.DOCX: b"PK\x03\x04",
    DocumentKind.PPTX: b"PK\x03\x04",
}


def _sniff_kind(head: bytes) -> DocumentKind | None:
    """Best-effort content check so the declared type matches the bytes."""
    if head.startswith(_MAGIC_BYTES[DocumentKind.PDF]):
        return DocumentKind.PDF
    if head.startswith(_MAGIC_BYTES[DocumentKind.DOCX]):
        # Both OOXML formats are ZIPs; distinguish by the first entry name.
        if b"word/" in head or b"_rels/.rels" in head:
            return DocumentKind.DOCX
        if b"ppt/" in head:
            return DocumentKind.PPTX
        return None
    return None


def _header_safe_filename(name: str) -> str:
    """Strip characters that could break or forge a Content-Disposition header."""
    safe = "".join(c for c in name if c.isprintable() and c not in '"\\\r\n')
    return safe.strip() or "report"


async def _read_limited(file: UploadFile, max_bytes: int) -> bytes:
    """Stream the upload, aborting as soon as the size limit is exceeded."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds the {max_bytes // (1024 * 1024)} MB upload limit.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.get("/health")
def health(settings: Settings = Depends(get_settings)) -> dict:
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.version,
        "ai_configured": settings.ai_configured(),
        "ai_model": settings.ai_model,
    }


@router.post(
    "/analyze",
    response_model=Report,
    summary="Upload a PDF/DOCX/PPTX and run the accessibility analysis.",
)
async def analyze(
    file: UploadFile = File(...),
    store: JobStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> Report:
    name = file.filename or "upload"
    kind = _detect_kind(name)
    if kind is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported file type. Upload a .pdf, .docx, or .pptx file.",
        )

    max_bytes = settings.max_upload_mb * 1024 * 1024
    data = await _read_limited(file, max_bytes)
    if len(data) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file is empty.",
        )

    # Verify the bytes match the declared extension (rejects renamed files).
    sniffed = _sniff_kind(data[:16])
    if sniffed is None or sniffed != kind:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="File content does not match its extension. Upload a real .pdf, .docx, or .pptx file.",
        )

    job_id = new_job_id()
    storage = JobStorage(settings, job_id)
    try:
        path = storage.save_upload(data, name)
        analysis = Analysis(path=path, kind=kind, size_bytes=len(data), filename=name)
        # Extraction is CPU-bound; keep it off the event loop.
        report = await run_in_threadpool(analysis.run)
        store.add(report)
        return report
    except HTTPException:
        raise
    except Exception as exc:
        # Log server-side detail; return a generic message to the client.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Analysis failed. Please retry with a different file.",
        ) from exc
    finally:
        storage.dispose()


@router.get(
    "/reports/{report_id}",
    response_model=Report,
    summary="Fetch a previously generated report by ID.",
)
def get_report(report_id: str, store: JobStore = Depends(get_store)) -> Report:
    report = store.get(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found or expired.")
    return report


@router.get(
    "/reports/{report_id}/download.json",
    summary="Download the report as JSON.",
)
def download_json(report_id: str, store: JobStore = Depends(get_store)) -> Response:
    report = store.get(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found or expired.")
    safe = _header_safe_filename(report.document.filename or "report")
    return Response(
        content=to_json(report),
        media_type="application/json",
        headers={
            "Content-Disposition":
                f'attachment; filename="{safe}.accesspilot.json"; '
                f"filename*=UTF-8''{quote(safe + '.accesspilot.json')}"
        },
    )


@router.get(
    "/reports/{report_id}/download.html",
    summary="Download the report as a self-contained HTML file.",
)
def download_html(report_id: str, store: JobStore = Depends(get_store)) -> Response:
    report = store.get(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found or expired.")
    safe = _header_safe_filename(report.document.filename or "report")
    return Response(
        content=to_html(report),
        media_type="text/html",
        headers={
            "Content-Disposition":
                f'attachment; filename="{safe}.accesspilot.html"; '
                f"filename*=UTF-8''{quote(safe + '.accesspilot.html')}"
        },
    )


@router.post(
    "/assistant",
    response_model=AssistantResponse,
    summary="Ask the (optional) AI assistant a question about the analysis.",
)
def assistant(
    payload: AssistantRequest,
    assistant: Assistant = Depends(get_assistant),
) -> AssistantResponse:
    result = assistant.ask(payload.question, payload.context)
    return AssistantResponse(**result)
