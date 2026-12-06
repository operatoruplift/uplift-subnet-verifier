class SubnetError(Exception):
    """a subnet call failed or could not be used."""


class SubnetTimeout(SubnetError):
    """the subnet did not answer before the time limit."""


class SubnetHTTPError(SubnetError):
    def __init__(self, status: int, body: bytes):
        super().__init__(f"subnet http {status}")
        self.status = status
        self.body = body


class UnusableOutput(SubnetError):
    """the subnet answered, but the body is not a verdict or a rubric."""

    def __init__(self, message: str, body: bytes | None = None):
        super().__init__(message)
        self.body = body


class ConfigError(SubnetError):
    """the live client is missing a key or the chosen model cannot see images."""
