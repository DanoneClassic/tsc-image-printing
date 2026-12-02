"""Errors whose message is safe and useful to show to the user."""


class LabelError(Exception):
    """Base class: interfaces catch this and show str(exc)."""


class InvalidInput(LabelError):
    """The user gave a bad option, size, text or file."""


class RenderError(LabelError):
    """The image or text could not be turned into a label bitmap."""


class ValidationError(LabelError):
    """The assembled TSPL does not match the expected structure."""


class TransportError(LabelError):
    """The printer could not be reached or refused the data."""
