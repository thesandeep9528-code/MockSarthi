"""WebRTC Signaling Service & Video Connection State Manager (Phase 11)."""

from datetime import datetime, timezone
import secrets
from typing import Optional
import uuid

from sqlalchemy import desc, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import (
    DatabaseConnectionError,
    InterviewStateError,
    MockSarthiError,
    VideoSignalingError,
)
from backend.app.core.logging import get_logger
from backend.app.models.video import VideoSessionConnectionRecord
from backend.app.schemas.video import (
    ICEServerConfig,
    VideoAnswerResponse,
    VideoConnectionStatusResponse,
    VideoICECandidateRequest,
    VideoMediaStateRequest,
    VideoOfferRequest,
    WebRTCConfigResponse,
)
from backend.app.services.interview.controller import (
    _assert_session_ownership,
    _get_session_or_404,
    _record_event,
)

logger = get_logger("services.video.signaling")


def build_webrtc_config(settings: Settings) -> WebRTCConfigResponse:
    """Return STUN/TURN ICE server configuration from environment variables."""
    servers: list[ICEServerConfig] = []
    if settings.webrtc_stun_urls:
        servers.append(ICEServerConfig(urls=settings.webrtc_stun_urls))

    turn_configured = bool(settings.webrtc_turn_url)
    if settings.webrtc_turn_url:
        servers.append(
            ICEServerConfig(
                urls=[settings.webrtc_turn_url],
                username=settings.webrtc_turn_username,
                credential=settings.webrtc_turn_credential,
            )
        )

    policy = settings.webrtc_ice_transport_policy
    if policy not in {"all", "relay"}:
        policy = "all"

    return WebRTCConfigResponse(
        ice_servers=servers,
        ice_transport_policy=policy,
        turn_configured=turn_configured,
    )


def _generate_sdp_answer_from_offer(offer_sdp: str) -> str:
    """Build a standards-compliant SDP answer matching the offer's media lines and mids."""
    lines = [ln.rstrip("\r") for ln in offer_sdp.splitlines() if ln.strip()]
    if not any(ln.startswith("v=0") for ln in lines) or not any(ln.startswith("m=") for ln in lines):
        raise VideoSignalingError("Invalid SDP offer: missing v=0 or media (m=) sections.")

    ufrag = secrets.token_urlsafe(6)
    pwd = secrets.token_urlsafe(24)

    answer_lines: list[str] = [
        "v=0",
        f"o=- {int(datetime.now(timezone.utc).timestamp())} 2 IN IP4 127.0.0.1",
        "s=MockSarthi-WebRTC-Session",
        "t=0 0",
    ]

    # Preserve BUNDLE group if present
    mids: list[str] = []
    for ln in lines:
        if ln.startswith("a=mid:"):
            mids.append(ln.split(":", 1)[1].strip())
    if mids:
        answer_lines.append(f"a=group:BUNDLE {' '.join(mids)}")

    # Copy fingerprint / ice-options / media blocks in order with recvonly/inactive attributes
    in_media = False
    fingerprint_line = next((ln for ln in lines if ln.startswith("a=fingerprint:")), None)

    for ln in lines:
        if ln.startswith("m="):
            in_media = True
            parts = ln.split()
            media_kind = parts[0]
            proto = parts[2] if len(parts) > 2 else "UDP/TLS/RTP/SAVPF"
            fmts = " ".join(parts[3:]) if len(parts) > 3 else "0"
            answer_lines.append(f"{media_kind} 9 {proto} {fmts}")
            answer_lines.append("c=IN IP4 0.0.0.0")
            answer_lines.append(f"a=ice-ufrag:{ufrag}")
            answer_lines.append(f"a=ice-pwd:{pwd}")
            if fingerprint_line:
                answer_lines.append(fingerprint_line)
            answer_lines.append("a=setup:active")
            answer_lines.append("a=rtcp-mux")
            answer_lines.append("a=recvonly")
        elif in_media and (
            ln.startswith("a=mid:")
            or ln.startswith("a=rtpmap:")
            or ln.startswith("a=fmtp:")
            or ln.startswith("a=rtcp-fb:")
        ):
            answer_lines.append(ln)

    return "\r\n".join(answer_lines) + "\r\n"


def _to_status_response(rec: VideoSessionConnectionRecord) -> VideoConnectionStatusResponse:
    return VideoConnectionStatusResponse(
        id=rec.id,
        session_id=rec.session_id,
        communication_mode=rec.communication_mode,
        webrtc_state=rec.webrtc_state,
        signaling_state=rec.signaling_state,
        ice_connection_state=rec.ice_connection_state,
        camera_available=rec.camera_available,
        camera_enabled=rec.camera_enabled,
        mic_available=rec.mic_available,
        mic_muted=rec.mic_muted,
        interruption_status=rec.interruption_status,
        failure_reason=rec.failure_reason,
        ice_candidate_count=rec.ice_candidate_count,
        reconnect_attempts=rec.reconnect_attempts,
        connection_latency_ms=rec.connection_latency_ms,
        connected_at=rec.connected_at,
        disconnected_at=rec.disconnected_at,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


def handle_video_offer(
    db: Session,
    session_id: str,
    request: VideoOfferRequest,
) -> VideoAnswerResponse:
    """Validate SDP offer, persist connection metadata, and return SDP answer."""
    record = _get_session_or_404(db, session_id)
    _assert_session_ownership(record, request.candidate_session_id)
    if record.status in {"COMPLETED", "CANCELLED"}:
        raise InterviewStateError(
            f"Cannot establish WebRTC connection when interview status is '{record.status}'."
        )

    answer_sdp = _generate_sdp_answer_from_offer(request.sdp)

    conn = VideoSessionConnectionRecord(
        id=str(uuid.uuid4()),
        session_id=session_id,
        communication_mode=record.communication_mode,
        webrtc_state="connecting",
        signaling_state="have-remote-offer",
        ice_connection_state="checking",
        camera_available=request.camera_available,
        camera_enabled=request.camera_enabled,
        mic_available=request.mic_available,
        mic_muted=request.mic_muted,
    )
    try:
        db.add(conn)
        _record_event(
            db,
            session_id=session_id,
            event_type="WEBRTC_OFFER_NEGOTIATED",
            details={
                "connection_id": conn.id,
                "camera_available": request.camera_available,
                "mic_available": request.mic_available,
            },
        )
        db.commit()
        db.refresh(conn)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("DB error saving WebRTC connection for session=%s: %s", session_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to persist WebRTC connection state.") from exc

    return VideoAnswerResponse(
        connection_id=conn.id,
        session_id=session_id,
        sdp=answer_sdp,
        sdp_type="answer",
        webrtc_state="connecting",
        signaling_state="stable",
    )


def record_ice_candidate(
    db: Session,
    session_id: str,
    request: VideoICECandidateRequest,
) -> dict[str, str | int]:
    """Record ICE candidate exchange for a WebRTC session connection."""
    record = _get_session_or_404(db, session_id)
    _assert_session_ownership(record, request.candidate_session_id)

    conn = _get_latest_or_by_id(db, session_id, request.connection_id)
    conn.ice_candidate_count += 1
    conn.last_heartbeat_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "connection_id": conn.id,
        "session_id": session_id,
        "ice_candidate_count": conn.ice_candidate_count,
    }


def update_media_and_connection_state(
    db: Session,
    session_id: str,
    request: VideoMediaStateRequest,
) -> VideoConnectionStatusResponse:
    """Update WebRTC connection state, camera/mic status, and interruption metadata."""
    record = _get_session_or_404(db, session_id)
    _assert_session_ownership(record, request.candidate_session_id)

    conn = _get_latest_or_by_id(db, session_id, request.connection_id, create_if_missing=True)
    now = datetime.now(timezone.utc)

    if request.webrtc_state is not None:
        conn.webrtc_state = request.webrtc_state
        if request.webrtc_state == "connected" and conn.connected_at is None:
            conn.connected_at = now
            conn.interruption_status = None
            conn.failure_reason = None
        elif request.webrtc_state in {"disconnected", "failed", "closed"}:
            conn.disconnected_at = now

    if request.ice_connection_state is not None:
        conn.ice_connection_state = request.ice_connection_state
    if request.signaling_state is not None:
        conn.signaling_state = request.signaling_state
    if request.camera_available is not None:
        conn.camera_available = request.camera_available
    if request.camera_enabled is not None:
        conn.camera_enabled = request.camera_enabled
    if request.mic_available is not None:
        conn.mic_available = request.mic_available
    if request.mic_muted is not None:
        conn.mic_muted = request.mic_muted
    if request.interruption_status is not None:
        conn.interruption_status = request.interruption_status
    if request.failure_reason is not None:
        conn.failure_reason = request.failure_reason
    if request.reconnect_attempt:
        conn.reconnect_attempts += 1
    if request.connection_latency_ms is not None:
        conn.connection_latency_ms = request.connection_latency_ms
    conn.last_heartbeat_at = now

    db.commit()
    db.refresh(conn)
    return _to_status_response(conn)


def get_video_connection_status(
    db: Session,
    session_id: str,
    candidate_session_id: Optional[str] = None,
) -> Optional[VideoConnectionStatusResponse]:
    """Return latest WebRTC connection state for a session, or None if not initialized."""
    record = _get_session_or_404(db, session_id)
    _assert_session_ownership(record, candidate_session_id)

    conn = db.execute(
        select(VideoSessionConnectionRecord)
        .where(VideoSessionConnectionRecord.session_id == session_id)
        .order_by(desc(VideoSessionConnectionRecord.created_at))
        .limit(1)
    ).scalar_one_or_none()
    if conn is None:
        return None
    return _to_status_response(conn)


def _get_latest_or_by_id(
    db: Session,
    session_id: str,
    connection_id: Optional[str],
    create_if_missing: bool = False,
) -> VideoSessionConnectionRecord:
    if connection_id:
        conn = db.get(VideoSessionConnectionRecord, connection_id)
        if conn is None or conn.session_id != session_id:
            raise MockSarthiError("WebRTC connection record not found for session.", status_code=404)
        return conn

    conn = db.execute(
        select(VideoSessionConnectionRecord)
        .where(VideoSessionConnectionRecord.session_id == session_id)
        .order_by(desc(VideoSessionConnectionRecord.created_at))
        .limit(1)
    ).scalar_one_or_none()
    if conn is not None:
        return conn

    if not create_if_missing:
        raise MockSarthiError("No active WebRTC connection found for session.", status_code=404)

    conn = VideoSessionConnectionRecord(
        id=str(uuid.uuid4()),
        session_id=session_id,
        communication_mode="video",
        webrtc_state="new",
        signaling_state="stable",
        ice_connection_state="new",
    )
    db.add(conn)
    db.flush()
    return conn
