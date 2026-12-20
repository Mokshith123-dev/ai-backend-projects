"""FastAPI application: the HTTP surface of the LLM Gateway.

Run locally:  uvicorn app.main:app --reload
Then open:    http://localhost:8000/          (dashboard)
              http://localhost:8000/docs      (OpenAPI / Swagger UI)
"""

from __future__ import annotations

from fastapi import FastAPI, Header, Request
from fastapi.responses import HTMLResponse, JSONResponse

from .config import Settings
from .dashboard import DASHBOARD_HTML
from .gateway import Gateway, GatewayError
from .providers import make_providers
from .rate_limit import make_limiter
from .schemas import ChatRequest
from .store import make_store

VERSION = "1.0.0"


def create_app(settings: Settings | None = None, providers=None,
               store=None, limiter=None) -> FastAPI:
    """App factory — tests inject in-memory store / failing providers."""
    settings = settings or Settings.from_env()
    gateway = Gateway(
        settings=settings,
        providers=providers or make_providers(settings),
        store=store or make_store(settings.database_url),
        limiter=limiter or make_limiter(settings.redis_url),
    )

    app = FastAPI(
        title="LLM Gateway with Smart Fallbacks",
        description=(
            "Learning/demo project: one gateway every LLM call runs through, "
            "with per-team budgets, token-bucket rate limits and automatic "
            "provider failover. Mock providers by default — no API keys needed."
        ),
        version=VERSION,
    )
    app.state.gateway = gateway
    app.state.settings = settings

    @app.exception_handler(GatewayError)
    async def gateway_error_handler(_: Request, exc: GatewayError) -> JSONResponse:
        body = {"error": exc.code, "detail": exc.message}
        if exc.attempts:
            body["attempts"] = exc.attempts
        headers = {}
        if exc.retry_after is not None:
            headers["Retry-After"] = str(exc.retry_after)
            body["retry_after_seconds"] = exc.retry_after
        return JSONResponse(status_code=exc.status_code, content=body,
                            headers=headers)

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def dashboard() -> str:
        return DASHBOARD_HTML

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "version": VERSION,
            "providers": {
                name: {
                    "mode": provider.mode,
                    "default_model": provider.default_model,
                    "circuit_breaker": gateway.breakers[name].state,
                }
                for name, provider in gateway.providers.items()
            },
            "teams": sorted(settings.teams),
            "rate_limiter": type(gateway.limiter).__name__,
            "store": type(gateway.store).__name__,
        }

    @app.post("/v1/chat")
    def chat(
        payload: ChatRequest,
        x_api_key: str | None = Header(default=None),
        x_demo_fail: str | None = Header(default=None),
    ) -> dict:
        """Route one chat request through budgets, limits and fallbacks.

        Demo header: ``X-Demo-Fail: openai`` forces that provider to
        fail for this request so failover can be seen on demand.
        """
        demo_fail = (
            {p.strip() for p in x_demo_fail.split(",") if p.strip()}
            if x_demo_fail else None
        )
        return gateway.chat(
            team_name=payload.team,
            messages=[m.model_dump() for m in payload.messages],
            provider=payload.provider,
            model=payload.model,
            api_key=x_api_key,
            demo_fail=demo_fail,
        )

    @app.get("/metrics")
    def metrics() -> dict:
        return gateway.metrics()

    @app.get("/teams")
    def teams() -> dict:
        return {"teams": [gateway.team_usage(name) for name in sorted(settings.teams)]}

    @app.get("/teams/{team}/usage")
    def team_usage(team: str) -> dict:
        return gateway.team_usage(team)

    @app.get("/requests/recent")
    def recent_requests(limit: int = 20) -> dict:
        return {"requests": gateway.store.recent_requests(limit=min(limit, 100))}

    return app


app = create_app()
