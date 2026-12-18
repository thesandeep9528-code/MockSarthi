"""Pydantic schemas for Real-Time Video Interview Mode & WebRTC Signaling (Phase 11)."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

WebRTCState = Literal[
    "new",
    "connecting",
    "connected",
    "disconnected",
    "failed",
    "closed",
]


class ICEServerConfig(BaseModel):
    """WebRTC ICE server (STUN/TURN) configuration."""

    urls: list[str]
    username: Optional[str] = None
    credential: Optional[str] = None


class WebRTCConfigResponse(BaseModel):
    """Browser RTCPeerConnection configuration (never exposes secrets when unconfigured)."""

    ice_servers: list[ICEServerConfig]
    ice_transport_policy: str = "all"
    turn_configured: bool = False


class VideoOfferRequest(BaseModel):
    """SDP offer submitted by browser RTCPeerConnection."""

    sdp: str = Field(..., min_length=10)
    sdp_type: Literal["offer"] = "offer"
    camera_available: bool = True
    camera_enabled: bool = True
    mic_available: bool = True
    mic_muted: bool = False
    candidate_session_id: Optional[str] = None


class VideoAnswerResponse(BaseModel):
    """SDP answer returned by FastAPI WebRTC signaling service."""

    connection_id: str
    session_id: str
    sdp: str
    sdp_type: Literal["answer"] = "answer"
    webrtc_state: WebRTCState
    signaling_state: str


class VideoICECandidateRequest(BaseModel):
    """Trickle ICE candidate exchanged during peer negotiation."""

    connection_id: Optional[str] = None
    candidate: str = Field(..., min_length=1)
    sdp_mid: Optional[str] = None
    sdp_mline_index: Optional[int] = None
    candidate_session_id: Optional[str] = None


class VideoMediaStateRequest(BaseModel):
    """Update WebRTC connection, camera, and microphone state."""

    connection_id: Optional[str] = None
    webrtc_state: Optional[WebRTCState] = None
    ice_connection_state: Optional[str] = None
    signaling_state: Optional[str] = None
    camera_available: Optional[bool] = None
    camera_enabled: Optional[bool] = None
    mic_available: Optional[bool] = None
    mic_muted: Optional[bool] = None
    interruption_status: Optional[str] = None
    failure_reason: Optional[str] = None
    reconnect_attempt: bool = False
    connection_latency_ms: Optional[float] = Field(default=None, ge=0.0)
    candidate_session_id: Optional[str] = None


class VideoConnectionStatusResponse(BaseModel):
    """Persisted WebRTC connection and media state summary."""

    id: str
    session_id: str
    communication_mode: str
    webrtc_state: str
    signaling_state: str
    ice_connection_state: str
    camera_available: bool
    camera_enabled: bool
    mic_available: bool
    mic_muted: bool
    interruption_status: Optional[str] = None
    failure_reason: Optional[str] = None
    ice_candidate_count: int
    reconnect_attempts: int
    connection_latency_ms: Optional[float] = None
    connected_at: Optional[datetime] = None
    disconnected_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class VideoModeSwitchRequest(BaseModel):
    """Switch active interview session safely across text, voice, and video."""

    target_mode: Literal["text", "voice", "video"]
    candidate_session_id: Optional[str] = None


class VideoModeSwitchResponse(BaseModel):
    """Confirmation of communication mode switch."""

    session_id: str
    previous_mode: str
    current_mode: str
    status: str
