from __future__ import annotations

import asyncio
import copy
import hashlib
import hmac
import re
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

from botocore.exceptions import ClientError
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from api.miniapp_auth import TelegramUser, current_user
from config.settings import get_settings
from database.db import SessionLocal
from database.models import Track
from storage.object_storage import ObjectStorageService

router = APIRouter(prefix="/miniapp-api")
PREVIEW_URL_TTL = 15 * 60
STREAM_CHUNK_SIZE = 64 * 1024
WAVEFORM_ANALYSIS_LIMIT = 60 * 1024 * 1024
_waveform_slots = asyncio.Semaphore(1)


def preview_signature(track_id: int, user_id: int, expires: int) -> str:
    message = f"miniapp-audio:{track_id}:{user_id}:{expires}".encode()
    return hmac.new(get_settings().telegram_bot_token.encode(), message, hashlib.sha256).hexdigest()


@router.get("/tracks/{track_id}/audio-url")
async def create_audio_url(track_id: int, user: TelegramUser = Depends(current_user)):
    storage = ObjectStorageService()
    if not storage.enabled:
        raise HTTPException(503, "Прослушивание аудио сейчас недоступно.")
    async with SessionLocal() as session:
        track = await session.get(Track, track_id)
        if track is None or not track.storage_key:
            raise HTTPException(404, "Аудиофайл этого трека не найден.")
    expires = int(time.time()) + PREVIEW_URL_TTL
    signature = preview_signature(track_id, user.id, expires)
    return {
        "url": f"/miniapp-api/audio/{track_id}?user_id={user.id}&expires={expires}&signature={signature}",
        "expires": expires,
    }


def _analyze_waveform(bucket: str, key: str) -> dict:
    """Build a compact RMS waveform and approximate high-energy drop markers."""
    import librosa
    import numpy as np

    storage = ObjectStorageService()
    suffix = Path(key).suffix or ".audio"
    settings = get_settings()
    path = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix="waveform-", suffix=suffix, dir=settings.temp_audio_dir, delete=False
        ) as temp:
            path = Path(temp.name)
            storage.client.download_fileobj(bucket, key, temp)
        samples, sample_rate = librosa.load(path.as_posix(), sr=11_025, mono=True)
        if samples.size == 0:
            raise ValueError("empty audio")
        hop = 2048
        rms = librosa.feature.rms(y=samples, frame_length=4096, hop_length=hop)[0]
        duration = len(samples) / sample_rate
        bar_count = min(240, max(80, int(duration / 1.5)))
        chunks = np.array_split(rms, bar_count)
        values = np.array([float(chunk.max(initial=0)) for chunk in chunks], dtype=np.float32)
        scale = max(float(np.percentile(values, 95)), 1e-6)
        peaks = np.clip(values / scale, 0.025, 1.0)

        # Loudness jumps are useful visual hints, but are not guaranteed musical drops.
        smooth_size = max(1, round(6 * sample_rate / hop))
        smooth = np.convolve(rms, np.ones(smooth_size) / smooth_size, mode="same")
        candidates = []
        min_gap = 10.0
        for index in range(max(1, smooth_size), len(smooth)):
            before = float(np.mean(smooth[max(0, index - smooth_size * 2):index]))
            current = float(smooth[index])
            second = index * hop / sample_rate
            if before > 1e-6 and current >= before * 1.55 and current >= scale * 0.16:
                if not candidates or second - candidates[-1] >= min_gap:
                    candidates.append(round(second, 1))

        return {
            "duration_sec": round(duration, 2),
            "peaks": [round(float(value), 3) for value in peaks],
            "drop_candidates": candidates[:24],
            "drop_markers_are_estimates": True,
        }
    finally:
        if path is not None:
            path.unlink(missing_ok=True)


@router.get("/tracks/{track_id}/waveform")
async def get_track_waveform(track_id: int, user: TelegramUser = Depends(current_user)):
    storage = ObjectStorageService()
    if not storage.enabled:
        raise HTTPException(503, "Анализ формы волны сейчас недоступен.")
    async with SessionLocal() as session:
        track = await session.get(Track, track_id)
        if track is None or not track.storage_key:
            raise HTTPException(404, "Аудиофайл этого трека не найден.")
        metadata = copy.deepcopy(track.raw_metadata or {})
        cached = metadata.get("waveform_v1") if isinstance(metadata, dict) else None
        if isinstance(cached, dict):
            return cached
        bucket = track.storage_bucket or storage.settings.storage_bucket
        key = track.storage_key

    try:
        head = await asyncio.to_thread(storage.client.head_object, Bucket=bucket, Key=key)
    except ClientError as exc:
        raise HTTPException(502, "Не удалось открыть аудиофайл для анализа.") from exc
    if int(head.get("ContentLength", 0)) > WAVEFORM_ANALYSIS_LIMIT:
        raise HTTPException(413, "Этот аудиофайл слишком большой для построения волны.")
    try:
        async with _waveform_slots:
            waveform = await asyncio.to_thread(_analyze_waveform, bucket, key)
    except Exception as exc:
        raise HTTPException(422, "Не удалось проанализировать форму волны этого файла.") from exc

    async with SessionLocal() as session:
        track = await session.get(Track, track_id)
        if track is not None:
            updated = copy.deepcopy(track.raw_metadata or {})
            if isinstance(updated, dict):
                updated["waveform_v1"] = waveform
                track.raw_metadata = updated
                await session.commit()
    return waveform


def _parse_range(value: str | None, size: int) -> tuple[int, int, bool]:
    if size <= 0:
        raise ValueError
    if not value:
        return 0, size - 1, False
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", value.strip())
    if not match or not any(match.groups()) or size <= 0:
        raise ValueError
    first, last = match.groups()
    if not first:
        suffix_length = int(last)
        if suffix_length <= 0:
            raise ValueError
        start, end = max(0, size - suffix_length), size - 1
    else:
        start = int(first)
        end = min(int(last), size - 1) if last else size - 1
    if start >= size or end < start:
        raise ValueError
    return start, end, True


@router.api_route("/audio/{track_id}", methods=["GET", "HEAD"])
async def stream_track_preview(
    track_id: int,
    user_id: int,
    expires: int,
    signature: str,
    request: Request,
    range_header: str | None = Header(default=None, alias="Range"),
):
    if (
        user_id < 0
        or not re.fullmatch(r"[0-9a-f]{64}", signature)
        or not int(time.time()) < expires <= int(time.time()) + PREVIEW_URL_TTL + 30
        or not hmac.compare_digest(signature, preview_signature(track_id, user_id, expires))
    ):
        raise HTTPException(403, "Ссылка на прослушивание истекла. Нажми Play ещё раз.")

    storage = ObjectStorageService()
    if not storage.enabled:
        raise HTTPException(503, "Хранилище аудио сейчас недоступно.")
    async with SessionLocal() as session:
        track = await session.get(Track, track_id)
        if track is None or not track.storage_key:
            raise HTTPException(404, "Аудиофайл этого трека не найден.")
        key = track.storage_key
        bucket = track.storage_bucket or storage.settings.storage_bucket

    try:
        metadata = await asyncio.to_thread(storage.client.head_object, Bucket=bucket, Key=key)
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code in {"404", "NoSuchKey", "NotFound"}:
            raise HTTPException(404, "Аудиофайл этого трека не найден.") from exc
        raise HTTPException(502, "Не удалось открыть аудиофайл.") from exc

    size = int(metadata.get("ContentLength", 0))
    try:
        start, end, partial = _parse_range(range_header, size)
    except ValueError as exc:
        raise HTTPException(416, "Запрошенный фрагмент аудио недоступен.",
                            headers={"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"}) from exc

    content_length = end - start + 1
    content_type = str(metadata.get("ContentType", "audio/mpeg"))
    if not content_type.startswith("audio/"):
        content_type = "audio/mpeg"
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(content_length),
        "Content-Type": content_type,
        "Cache-Control": "private, no-store",
        "Content-Disposition": f"inline; filename=track-{track_id}.mp3",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    }
    if partial:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    status_code = 206 if partial else 200
    if range_header and partial:
        range_value = f"bytes={start}-{end}"
    else:
        range_value = None
    if request.method == "HEAD":
        return Response(status_code=status_code, headers=headers)
    try:
        body_response = await asyncio.to_thread(
            storage.client.get_object,
            **({"Bucket": bucket, "Key": key, "Range": range_value}
               if range_value else {"Bucket": bucket, "Key": key}),
        )
    except ClientError as exc:
        raise HTTPException(502, "Не удалось открыть аудиофайл.") from exc
    body = body_response["Body"]

    def chunks() -> Iterator[bytes]:
        try:
            yield from body.iter_chunks(chunk_size=STREAM_CHUNK_SIZE)
        finally:
            body.close()

    return StreamingResponse(chunks(), status_code=status_code, headers=headers)
