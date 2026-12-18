"""Application-wide exceptions and FastAPI error handlers."""

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend.app.core.logging import get_logger

logger = get_logger("exceptions")


class MockSarthiError(Exception):
    """Base exception for application-level errors."""

    def __init__(self, message: str, status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class DatabaseConnectionError(MockSarthiError):
    """Raised when the database cannot be reached or initialized."""

    def __init__(self, message: str = "Database connection failed."):
        super().__init__(message=message, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


class ConfigurationError(MockSarthiError):
    """Raised when required service configuration (e.g. API key) is missing."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


class ResumeValidationError(MockSarthiError):
    """Raised when an uploaded resume file fails type, size, or integrity validation."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_400_BAD_REQUEST)


class ResumeExtractionError(MockSarthiError):
    """Raised when PDF text extraction fails or the PDF has no extractable text."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)


class LLMServiceError(MockSarthiError):
    """Raised when the LLM provider fails, times out, hits rate limits, or returns invalid output."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_502_BAD_GATEWAY,
    ):
        super().__init__(message=message, status_code=status_code)


class JDValidationError(MockSarthiError):
    """Raised when a job description submission fails input validation."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_400_BAD_REQUEST)


class QuestionValidationError(MockSarthiError):
    """Raised when a question generation configuration fails validation."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_400_BAD_REQUEST)


class InterviewValidationError(MockSarthiError):
    """Raised when an interview session input or answer fails validation."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_400_BAD_REQUEST)


class InterviewStateError(MockSarthiError):
    """Raised when an invalid interview session state transition is attempted."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_409_CONFLICT)


class EvaluationValidationError(MockSarthiError):
    """Raised when an evaluation request or weight configuration is invalid."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_400_BAD_REQUEST)


class EvaluationStateError(MockSarthiError):
    """Raised when a duplicate or invalid evaluation transition is attempted."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_409_CONFLICT)


class FollowUpValidationError(MockSarthiError):
    """Raised when a follow-up request or constraint fails validation."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_400_BAD_REQUEST)


class VoiceValidationError(MockSarthiError):
    """Raised when voice audio input, format, size, or state validation fails."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_400_BAD_REQUEST)


class VoiceProcessingError(MockSarthiError):
    """Raised when Speech-to-Text or Text-to-Speech processing fails."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_502_BAD_GATEWAY)


class VideoSignalingError(MockSarthiError):
    """Raised when WebRTC signaling or media state validation fails."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_400_BAD_REQUEST)


class RecordingValidationError(MockSarthiError):
    """Raised when recording consent, file type, or size validation fails."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_400_BAD_REQUEST)


class RecordingStateError(MockSarthiError):
    """Raised when an invalid recording state transition or duplicate recording occurs."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_409_CONFLICT)


class RecordingStorageError(MockSarthiError):
    """Raised when private recording storage or deletion fails."""

    def __init__(self, message: str):
        super().__init__(message=message, status_code=status.HTTP_502_BAD_GATEWAY)


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers on the FastAPI application."""

    @app.exception_handler(MockSarthiError)
    async def mocksarthi_error_handler(request: Request, exc: MockSarthiError) -> JSONResponse:
        logger.error("Application error on %s %s: %s", request.method, request.url.path, exc.message)
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "error_type": exc.__class__.__name__},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        logger.warning("Validation error on %s %s: %s", request.method, request.url.path, exc.errors())
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": "Request validation failed.", "errors": exc.errors()},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An unexpected internal server error occurred."},
        )
