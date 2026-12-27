"""All configuration enters the program here, once, at startup."""
import os
from dataclasses import dataclass


# region: settings
@dataclass(frozen=True)
class Settings:
    environment: str
    database_url: str
    session_secret: str
    webhook_secret: str
    ai_enabled: bool

    @classmethod
    def from_env(cls) -> "Settings":
        environment = os.environ.get("APP_ENV", "development")
        settings = cls(
            environment=environment,
            database_url=os.environ.get("DATABASE_URL", "sqlite:///slotwise.db"),
            session_secret=os.environ.get("SESSION_SECRET", "dev-only-secret"),
            webhook_secret=os.environ.get("WEBHOOK_SECRET", "dev-only-webhook"),
            ai_enabled=os.environ.get("AI_ENABLED", "false").lower() == "true",
        )
        settings.check()
        return settings

    def check(self) -> None:
        """Refuse to start in production with a development secret."""
        if self.environment != "production":
            return
        for name in ("session_secret", "webhook_secret"):
            value = getattr(self, name)
            if value.startswith("dev-only") or len(value) < 32:
                raise RuntimeError(f"{name.upper()} is missing or too weak")
# endregion
