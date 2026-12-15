class AppError(Exception):
    """code (optional) is a stable name the frontend can act on, sent next to the message."""

    def __init__(self, message: str, status_code: int = 400, code: str | None = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


JOB_ON_SHIPPER = "job_on_shipper"


def job_on_shipper_error(job_number: str, ship_number: str) -> AppError:
    """Delete refused until the user agrees to take the job off its shipper."""
    return AppError(
        f"Job {job_number} is on shipper {ship_number}. Remove it from the shipper and delete the job?",
        status_code=409,
        code=JOB_ON_SHIPPER,
    )


class PdfValidationError(AppError):
    def __init__(self, message: str):
        super().__init__(message, status_code=400)


class NotFoundError(AppError):
    def __init__(self, message: str = "Purchase order not found."):
        super().__init__(message, status_code=404)


class PdfStorageError(AppError):
    def __init__(self, message: str, status_code: int = 503):
        super().__init__(message, status_code=status_code)


class ConflictError(AppError):
    def __init__(self, message: str):
        super().__init__(message, status_code=409)
