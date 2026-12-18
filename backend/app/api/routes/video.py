"""Real-Time Video Interview Mode & WebRTC Signaling Routes (Phase 11)."""

from typing import Optional

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import MockSarthiError
from backend.app.core.logging import get_logger
from backend.app.database.session import get_db, get_session_factory
from backend.app.schemas.video import (
    VideoAnswerResponse,
    VideoConnectionStatusResponse,
    VideoICECandidateRequest,
    VideoMediaStateRequest,
    VideoModeSwitchRequest,
    VideoModeSwitchResponse,
    VideoOfferRequest,
    WebRTCConfigResponse,
)
from backend.app.services.video.webrtc_signaling import (
    build_webrtc_config,
    get_video_connection_status,
    handle_video_offer,
    record_ice_candidate,
    update_media_and_connection_state,
)
from backend.app.services.voice.voice_adapter import switch_communication_mode

logger = get_logger("api.routes.video")
router = APIRouter(prefix="/api/v1/video", tags=["Video Interview Mode"])


@router.get(
    "/config",
    response_model=WebRTCConfigResponse,
    summary="Get STUN/TURN WebRTC ICE server configuration",
)
def get_webrtc_config(settings: Settings = Depends(get_settings)) -> WebRTCConfigResponse:
    return build_webrtc_config(settings)


@router.post(
    "/sessions/{session_id}/offer",
    response_model=VideoAnswerResponse,
    summary="Exchange WebRTC SDP offer for an SDP answer",
)
def negotiate_offer(
    session_id: str,
    request: VideoOfferRequest,
    db: Session = Depends(get_db),
) -> VideoAnswerResponse:
    return handle_video_offer(db=db, session_id=session_id, request=request)


@router.post(
    "/sessions/{session_id}/ice-candidate",
    summary="Register a WebRTC ICE candidate",
)
def add_ice_candidate(
    session_id: str,
    request: VideoICECandidateRequest,
    db: Session = Depends(get_db),
) -> dict[str, str | int]:
    return record_ice_candidate(db=db, session_id=session_id, request=request)


@router.post(
    "/sessions/{session_id}/state",
    response_model=VideoConnectionStatusResponse,
    summary="Update WebRTC connection and camera/microphone state",
)
def post_media_state(
    session_id: str,
    request: VideoMediaStateRequest,
    db: Session = Depends(get_db),
) -> VideoConnectionStatusResponse:
    return update_media_and_connection_state(db=db, session_id=session_id, request=request)


@router.get(
    "/sessions/{session_id}/state",
    response_model=Optional[VideoConnectionStatusResponse],
    summary="Get latest WebRTC connection and media state for a session",
)
def get_media_state(
    session_id: str,
    candidate_session_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> Optional[VideoConnectionStatusResponse]:
    return get_video_connection_status(
        db=db,
        session_id=session_id,
        candidate_session_id=candidate_session_id,
    )


@router.post(
    "/sessions/{session_id}/mode",
    response_model=VideoModeSwitchResponse,
    summary="Switch active interview session safely across text, voice, and video",
)
def switch_video_mode(
    session_id: str,
    request: VideoModeSwitchRequest,
    db: Session = Depends(get_db),
) -> VideoModeSwitchResponse:
    res = switch_communication_mode(
        db=db,
        session_id=session_id,
        target_mode=request.target_mode,
        candidate_session_id=request.candidate_session_id,
    )
    return VideoModeSwitchResponse(
        session_id=res.session_id,
        previous_mode=res.previous_mode,
        current_mode=res.current_mode,
        status=res.status,
    )


@router.websocket("/ws/{session_id}")
async def video_signaling_websocket(websocket: WebSocket, session_id: str) -> None:
    """Real-time WebRTC signaling WebSocket (offer/answer, ICE, and media state)."""
    await websocket.accept()
    settings = get_settings()

    try:
        while True:
            payload = await websocket.receive_json()
            msg_type = payload.get("type")

            if msg_type == "ping":
                await websocket.send_json({"type": "pong"})
                continue

            if msg_type == "get_config":
                cfg = build_webrtc_config(settings)
                await websocket.send_json({"type": "config", "data": cfg.model_dump(mode="json")})
                continue

            db = get_session_factory()()
            try:
                if msg_type == "offer":
                    req = VideoOfferRequest(
                        sdp=payload.get("sdp", ""),
                        camera_available=bool(payload.get("camera_available", True)),
                        camera_enabled=bool(payload.get("camera_enabled", True)),
                        mic_available=bool(payload.get("mic_available", True)),
                        mic_muted=bool(payload.get("mic_muted", False)),
                        candidate_session_id=payload.get("candidate_session_id"),
                    )
                    ans = handle_video_offer(db=db, session_id=session_id, request=req)
                    await websocket.send_json({"type": "answer", "data": ans.model_dump(mode="json")})

                elif msg_type == "ice_candidate":
                    req_ice = VideoICECandidateRequest(
                        connection_id=payload.get("connection_id"),
                        candidate=payload.get("candidate", ""),
                        sdp_mid=payload.get("sdp_mid"),
                        sdp_mline_index=payload.get("sdp_mline_index"),
                        candidate_session_id=payload.get("candidate_session_id"),
                    )
                    res_ice = record_ice_candidate(db=db, session_id=session_id, request=req_ice)
                    await websocket.send_json({"type": "ice_ack", "data": res_ice})

                elif msg_type == "media_state":
                    req_state = VideoMediaStateRequest(
                        connection_id=payload.get("connection_id"),
                        webrtc_state=payload.get("webrtc_state"),
                        ice_connection_state=payload.get("ice_connection_state"),
                        signaling_state=payload.get("signaling_state"),
                        camera_available=payload.get("camera_available"),
                        camera_enabled=payload.get("camera_enabled"),
                        mic_available=payload.get("mic_available"),
                        mic_muted=payload.get("mic_muted"),
                        interruption_status=payload.get("interruption_status"),
                        failure_reason=payload.get("failure_reason"),
                        reconnect_attempt=bool(payload.get("reconnect_attempt", False)),
                        connection_latency_ms=payload.get("connection_latency_ms"),
                        candidate_session_id=payload.get("candidate_session_id"),
                    )
                    st_res = update_media_and_connection_state(
                        db=db,
                        session_id=session_id,
                        request=req_state,
                    )
                    await websocket.send_json({"type": "state_ack", "data": st_res.model_dump(mode="json")})

                else:
                    await websocket.send_json(
                        {"type": "error", "detail": f"Unknown signaling message type: {msg_type}"}
                    )
            except MockSarthiError as exc:
                await websocket.send_json({"type": "error", "detail": exc.message})
            except Exception as exc:
                await websocket.send_json({"type": "error", "detail": str(exc)})
            finally:
                db.close()
    except WebSocketDisconnect:
        logger.info("Video signaling WebSocket disconnected for session=%s", session_id)
