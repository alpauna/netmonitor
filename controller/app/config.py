from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NETMONITOR_")

    database_url: str = "postgresql+asyncpg://netmonitor:netmonitor@postgres:5432/netmonitor"
    heartbeat_timeout_seconds: int = 30
    offline_sweep_interval_seconds: int = 10

    # WireGuard overlay
    wg_key_dir: str = "/data/wg"
    wg_listen_port: int = 51820
    wg_subnet_cidr: str = "10.60.0.0/24"
    # Public host:port agents should dial to reach this controller's WG endpoint.
    # Must be set by the operator -- the controller can't infer its own reachable address.
    wg_server_endpoint: str = "CHANGE_ME:51820"


settings = Settings()
