import logfire


def configure_logfire() -> None:
    """Trace agent runs, model requests, tool calls and outgoing HTTP requests.

    Data is sent only when Logfire credentials exist: a `.logfire/` directory or `LOGFIRE_TOKEN`.
    """
    logfire.configure(service_name="weather-agent", send_to_logfire="if-token-present")
    logfire.instrument_pydantic_ai()
    # Covers httpx2 too. The ignore is for the `httpx` types in its signature: httpx isn't installed here.
    logfire.instrument_httpx()  # pyright: ignore[reportUnknownMemberType]
