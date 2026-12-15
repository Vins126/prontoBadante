"""LLM errors. Messages never contain the API key or prompt contents."""


class LlmError(Exception):
    """Base class for every LLM failure."""


class LlmTransportError(LlmError):
    """The provider could not be reached or kept failing (network, 429, 5xx)."""


class LlmOutputError(LlmError):
    """The model kept returning output that does not match the schema."""


class MissingRecordingError(LlmError):
    """Replay mode found no recorded response for this prompt."""
