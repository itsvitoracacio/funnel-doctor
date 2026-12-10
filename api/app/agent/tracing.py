"""LangSmith tracing. Explicit client and tracer, so it works from `.env` without exporting LANGSMITH_* to the process."""

import warnings
from dataclasses import dataclass

from langchain_core.tracers.langchain import LangChainTracer
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config import get_settings


class _TraceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    langsmith_api_key: str = ""
    langsmith_project: str = ""
    langsmith_endpoint: str = "https://api.smith.langchain.com"


@dataclass
class Trace:
    tracer: LangChainTracer
    project: str

    def url(self) -> str | None:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter(
                    "ignore"
                )  # langchain-core still calls the deprecated Client.get_run_url
                return self.tracer.get_run_url()
        except Exception:
            return None


def start_trace() -> Trace | None:
    """A tracer for one agent call, or None when no LangSmith key is configured."""
    t = _TraceSettings()
    if not t.langsmith_api_key:
        return None
    from langsmith import Client

    project = t.langsmith_project or f"funnel-doctor-{get_settings().app_env}"
    client = Client(api_key=t.langsmith_api_key, api_url=t.langsmith_endpoint)
    return Trace(LangChainTracer(project_name=project, client=client), project)
