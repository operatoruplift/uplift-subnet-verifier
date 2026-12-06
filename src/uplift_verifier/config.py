import os
from dataclasses import dataclass
from pathlib import Path

CHUTES_NETUID = 64
YUGOS_NETUID = 34
DEFAULT_CHUTES_MODEL = "Qwen/Qwen3.5-27B-TEE"
DEFAULT_CHUTES_BASE = "https://llm.chutes.ai/v1"
DEFAULT_YUGOS_MODEL = "yugos"
DEFAULT_YUGOS_BASE = "https://api.yugos.ai/v1"


def load_dotenv(path: Path) -> None:
    """fill missing environment variables from a local env file.

    existing variables win. values are not printed.
    """
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


@dataclass(frozen=True)
class Settings:
    mode: str
    chutes_api_key: str
    chutes_model: str
    chutes_base_url: str
    chutes_timeout: float
    chutes_json_mode: bool
    yugos_api_key: str
    yugos_model: str
    yugos_base_url: str
    yugos_timeout: float
    central_base_url: str
    central_api_key: str
    central_model: str
    central_timeout: float

    def chutes_is_live(self) -> bool:
        if self.mode == "mock":
            return False
        if self.mode == "live":
            return True
        return bool(self.chutes_api_key)

    def yugos_is_live(self) -> bool:
        if self.mode == "mock":
            return False
        if self.mode == "live":
            return True
        return bool(self.yugos_api_key)

    def central_is_configured(self) -> bool:
        return bool(self.central_api_key and self.central_base_url and self.central_model)


def _float_env(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number") from exc
    if value <= 0:
        raise ValueError(f"{name} must be greater than 0")
    return value


def load_settings(env_file: Path | None = None) -> Settings:
    if env_file is not None:
        load_dotenv(env_file)
    mode = os.environ.get("UPLIFT_MODE", "auto").strip().lower() or "auto"
    if mode not in {"auto", "mock", "live"}:
        raise ValueError("UPLIFT_MODE must be auto, mock, or live")
    json_mode = os.environ.get("CHUTES_JSON_MODE", "1").strip().lower()
    return Settings(
        mode=mode,
        chutes_api_key=os.environ.get("CHUTES_API_KEY", "").strip(),
        chutes_model=os.environ.get("CHUTES_VISION_MODEL", DEFAULT_CHUTES_MODEL).strip()
        or DEFAULT_CHUTES_MODEL,
        chutes_base_url=os.environ.get("CHUTES_BASE_URL", DEFAULT_CHUTES_BASE).strip().rstrip("/")
        or DEFAULT_CHUTES_BASE,
        chutes_timeout=_float_env("CHUTES_TIMEOUT_SECONDS", 45),
        chutes_json_mode=json_mode not in {"0", "false", "no"},
        yugos_api_key=os.environ.get("YUGOS_API_KEY", "").strip(),
        yugos_model=os.environ.get("YUGOS_MODEL", DEFAULT_YUGOS_MODEL).strip()
        or DEFAULT_YUGOS_MODEL,
        yugos_base_url=os.environ.get("YUGOS_BASE_URL", DEFAULT_YUGOS_BASE).strip().rstrip("/")
        or DEFAULT_YUGOS_BASE,
        yugos_timeout=_float_env("YUGOS_TIMEOUT_SECONDS", 30),
        central_base_url=os.environ.get("CENTRAL_REVIEWER_BASE_URL", "").strip().rstrip("/"),
        central_api_key=os.environ.get("CENTRAL_REVIEWER_API_KEY", "").strip(),
        central_model=os.environ.get("CENTRAL_REVIEWER_MODEL", "").strip(),
        central_timeout=_float_env("CENTRAL_REVIEWER_TIMEOUT_SECONDS", 45),
    )
