
class CargoPackException(Exception):
    """Base exception class for cargo-pack."""

class CargoPackConfigError(CargoPackException):
    """Exception raised for errors in the cargo-pack configuration."""

class LifecycleError(CargoPackException):
    """Exception raised for errors in the cargo-pack lifecycle."""