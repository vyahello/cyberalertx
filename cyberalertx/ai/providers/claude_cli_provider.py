"""Claude CLI provider — Claude Code headless (`claude -p`) as the content engine.

This is the drop-in replacement for `AnthropicProvider` that does NOT use an
`ANTHROPIC_API_KEY`. Instead of hitting `api.anthropic.com` through the SDK, it
shells out to the locally-installed `claude` CLI in headless print mode and
reuses whatever auth that CLI is logged into (subscription or token). The model
is "you" — the same Claude Code agent — rather than a metered Haiku API call.

How it maps onto the `LLMProvider` contract:

  * **(system, user) → CLI invocation.** The byte-stable journalist system
    prompt goes in via `--system-prompt` (a *full* override, not an append) so
    the persona/rules are exactly what `render_prompts()` produced — no Claude
    Code coding-agent framing leaks in. The per-item user prompt is piped on
    stdin (the "prompt" turn). `--exclude-dynamic-system-prompt-sections`
    strips the env/git/dynamic blocks so the agent is a clean journalist.

  * **Structured output.** The CLI has no Pydantic-schema mode like the SDK's
    `messages.parse()`, so we append the JSON Schema of `ThreatPostResponse`
    to the system prompt and demand a single raw JSON object back. We then
    extract + validate it ourselves into `ThreatPostResponse`. A malformed or
    non-JSON answer raises → the generator falls back to rule-based, exactly
    like a Pydantic validation error on the Anthropic path.

  * **Failure semantics.** Anything wrong — CLI missing, not logged in,
    non-zero exit, timeout, error envelope, unparseable JSON — raises so the
    caller's existing try/except falls through to the deterministic generator.
    Infrastructure failures raise `ProviderUnavailable` (a RuntimeError), so a
    caller that can wait (the Threads writer) tells them apart: the CLI cannot
    be found or started, it timed out or was killed by a signal, or its error
    envelope reports a connection failure, a usage limit, a rate limit, an
    overload or a server error (see `_unavailable`). Everything else, from
    "Not logged in" and other authentication errors to a bad answer, stays a
    plain RuntimeError.

Switching back to Haiku is a one-liner: set `CYBERALERTX_AI_PROVIDER=anthropic`
(the AnthropicProvider and all its logic are left fully intact).

Operational note: the box that runs the pipeline must have the `claude` CLI
installed AND a subscription login — either `~/.claude/.credentials.json` (from
interactive `claude` /login) or a `CLAUDE_CODE_OAUTH_TOKEN` from
`claude setup-token`. If neither is reachable, every render raises "Not logged
in" and the generator quietly falls back to rule-based.

Billing note (important): the CLI bills the metered API — NOT your subscription
— whenever `ANTHROPIC_API_KEY` (or `ANTHROPIC_AUTH_TOKEN`) is present in its
environment. Since `.env` and the systemd `EnvironmentFile` inject that key, we
strip it from the subprocess env (see `_BILLING_ENV_VARS`). We also pull the
subscription token (`CLAUDE_CODE_OAUTH_TOKEN`) from `~/.config/claude/env` when
it isn't already exported — `setup-token` writes it there but nothing loads it
into a headless subprocess, so without this the CLI can't find the subscription
and would either fall back to the API key (billed) or report "Not logged in".
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from ..models import ThreatPostResponse
from ..provider import ProviderUnavailable

logger = logging.getLogger(__name__)

# Env vars that make the `claude` CLI authenticate (and BILL) via the
# pay-per-token API instead of the user's OAuth subscription. We strip these
# from the subprocess environment so headless renders go through the
# subscription login (`claude` / `claude setup-token`) — the whole point of
# using the CLI over AnthropicProvider. `.env` puts ANTHROPIC_API_KEY into the
# process (and systemd injects it via EnvironmentFile), so without this the CLI
# silently charges the API key at Opus rates. If neither is stripped you pay
# twice over: subscription AND metered API.
_BILLING_ENV_VARS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")

# The subscription token minted by `claude setup-token`. The CLI reads it from
# the environment, but it's typically stored in `~/.config/claude/env` (an
# `export CLAUDE_CODE_OAUTH_TOKEN=...` line) that NOTHING auto-loads into a
# subprocess. So a headless `claude -p` finds neither this var nor a
# `~/.claude/.credentials.json` and reports "Not logged in". We load it from
# that file ourselves so subscription auth works for manual and systemd runs
# alike, with no duplication of the secret into `.env` or the unit file.
_OAUTH_TOKEN_VAR = "CLAUDE_CODE_OAUTH_TOKEN"
_DEFAULT_OAUTH_ENV_FILE = "~/.config/claude/env"

# Where `claude` commonly installs. systemd runs services with a minimal PATH
# (`/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`) that omits
# ~/.local/bin — the npm-global default for the CLI. So a bare `claude` resolves
# fine in an interactive shell but NOT under the timer, which silently dropped
# us to rule-based (unpersisted) renders. We search these as a fallback so the
# provider works without hard-coding an absolute path in every deployment.
_FALLBACK_BIN_DIRS = (
    "~/.local/bin",
    "/usr/local/bin",
    "/usr/bin",
    "/opt/homebrew/bin",  # macOS dev boxes
)


def _resolve_binary(binary: str) -> Optional[str]:
    """Find the `claude` executable, robust to a minimal PATH.

    1. Normal PATH lookup (also handles an absolute/relative path with a
       separator — `shutil.which` checks it directly).
    2. If that misses AND `binary` is a bare name, probe common install dirs.
    Returns the resolved path or None.
    """
    found = shutil.which(binary)
    if found:
        return found
    if os.sep in binary:  # an explicit path was given and it wasn't executable
        return None
    for directory in _FALLBACK_BIN_DIRS:
        candidate = os.path.join(os.path.expanduser(directory), binary)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def _load_env_file(path: str) -> Dict[str, str]:
    """Parse a shell-style env file (`export KEY=VALUE` / `KEY=VALUE` lines).

    Best-effort: a missing/unreadable file yields {}. Quotes are stripped;
    comment and blank lines are skipped. We only need the OAuth token, but we
    return everything so the caller can decide what to pull through.
    """
    out: Dict[str, str] = {}
    try:
        text = Path(path).expanduser().read_text(encoding="utf-8")
    except OSError:
        return out
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        out[key.strip()] = val.strip().strip("'\"")
    return out


# Appended to the (already schema-aware) system prompt. render_prompts() ends
# with a one-line "respond with a single JSON object" note aimed at the SDK's
# structured-output mode; the CLI has no such mode, so we spell out the exact
# schema and the no-prose / no-fence rules the extractor depends on.
def _build_format_instruction(schema_json: str) -> str:
    return (
        "\n\nRESPONSE FORMAT — STRICT AND NON-NEGOTIABLE:\n"
        "Reply with EXACTLY ONE raw JSON object and nothing else. Do NOT wrap it\n"
        "in markdown code fences, do NOT add explanations, preamble, or trailing\n"
        "commentary, and do NOT use any tools — just emit the JSON. The object\n"
        "MUST conform to this JSON Schema (a `ThreatPostResponse`):\n"
        f"{schema_json}\n"
        "Every required field must be present. Output the JSON object now."
    )


def _build_json_instruction(schema_json: str) -> str:
    """Format note for `generate_json`: same contract, caller-supplied schema."""
    return (
        "\n\nRESPONSE FORMAT — STRICT AND NON-NEGOTIABLE:\n"
        "Reply with EXACTLY ONE raw JSON object and nothing else. No markdown\n"
        "fences, no explanations, no tools. The object MUST conform to this\n"
        f"JSON Schema:\n{schema_json}\n"
        "Output the JSON object now."
    )


class ClaudeCliProvider:
    """Sync provider backed by the `claude` CLI in headless (`-p`) mode.

    Construction is cheap (just resolves the binary). Reuse the instance —
    each `generate_post()` spawns one short-lived `claude -p` subprocess.
    """

    def __init__(
        self,
        *,
        binary: str = "claude",
        model: Optional[str] = None,
        timeout_seconds: int = 120,
        effort: Optional[str] = None,
        extra_args: Optional[List[str]] = None,
        use_subscription: bool = True,
        oauth_env_file: Optional[str] = _DEFAULT_OAUTH_ENV_FILE,
    ) -> None:
        resolved = _resolve_binary(binary)
        if resolved is None:
            # Mirror AnthropicProvider's "missing dep is a clear error, not
            # import death" contract: raise RuntimeError so the factory logs
            # it and stays offline (rule-based) instead of crashing.
            raise ProviderUnavailable(
                f"claude CLI not found (looked for {binary!r} on PATH and in "
                f"{', '.join(_FALLBACK_BIN_DIRS)}). Install Claude Code or set "
                "CYBERALERTX_CLAUDE_CLI_BIN to its absolute path.",
                kind="missing",
            )
        self._binary = resolved
        self._model = model
        self._timeout = timeout_seconds
        # `--effort` for every call (O107). None passes no flag, and the CLI
        # then uses whatever the logged-in user's settings say.
        self._effort = effort
        self._extra_args = list(extra_args or [])
        # When True (default), strip ANTHROPIC_API_KEY/ANTHROPIC_AUTH_TOKEN from
        # the subprocess env so the CLI bills the OAuth subscription, not the
        # metered API. Set False only if you deliberately want API-key billing
        # (then AnthropicProvider is usually the better choice).
        self._use_subscription = use_subscription
        # File to source CLAUDE_CODE_OAUTH_TOKEN from when it isn't already in
        # the environment (default `~/.config/claude/env`). None disables it.
        self._oauth_env_file = oauth_env_file
        # Cache the schema once — it's identical for every call.
        self._schema_json = json.dumps(
            ThreatPostResponse.model_json_schema(), ensure_ascii=False
        )
        self.name = f"claude-cli:{model or 'default'}"

    def generate_post(self, system: str, user: str) -> ThreatPostResponse:
        """Run `claude -p`, parse its JSON answer into a ThreatPostResponse.

        Raises (→ generator falls back to rule-based) on:
          * CLI not logged in / auth failure
          * non-zero exit or timeout
          * error envelope (`is_error: true`) or a refusal
          * a response that isn't a single valid ThreatPostResponse JSON object
        """
        payload = self._run(system + _build_format_instruction(self._schema_json), user)
        try:
            return ThreatPostResponse.model_validate_json(payload)
        except Exception as exc:  # pydantic ValidationError / json errors
            raise RuntimeError(
                f"claude CLI returned a non-conforming ThreatPostResponse: {exc}"
            ) from exc

    def generate_json(
        self, system: str, user: str, *, schema: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Run `claude -p` for an arbitrary JSON-Schema-shaped object.

        The CLI has no server-side schema enforcement, so the schema is spelled
        out in the system prompt exactly as for `generate_post`, and the caller
        validates the returned object against its own model. Same failure
        semantics: anything that is not one JSON object raises.
        """
        schema_json = json.dumps(dict(schema), ensure_ascii=False)
        payload = self._run(system + _build_json_instruction(schema_json), user)
        try:
            data = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"claude CLI returned invalid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise RuntimeError("claude CLI JSON answer was not an object")
        return data

    def _run(self, system_full: str, user: str) -> str:
        """One `claude -p` subprocess. Returns the JSON object text it answered."""
        cmd: List[str] = [
            self._binary,
            "-p",
            "--output-format", "json",
            "--system-prompt", system_full,
            "--exclude-dynamic-system-prompt-sections",
        ]
        if self._model:
            cmd += ["--model", self._model]
        if self._effort:
            cmd += ["--effort", self._effort]
        cmd += self._extra_args

        # Force subscription (OAuth) auth: (1) make sure the subscription token
        # is present — load it from the Claude env file if it isn't already in
        # the environment — and (2) hide the API-key vars so `claude` can't
        # fall back to metered API billing. `.env` / systemd EnvironmentFile
        # inject ANTHROPIC_API_KEY into our process; if the subprocess inherits
        # it, `claude` silently bills the API at Opus rates.
        env = os.environ.copy()
        if self._use_subscription:
            if self._oauth_env_file and _OAUTH_TOKEN_VAR not in env:
                token = _load_env_file(self._oauth_env_file).get(_OAUTH_TOKEN_VAR)
                if token:
                    env[_OAUTH_TOKEN_VAR] = token
            for var in _BILLING_ENV_VARS:
                env.pop(var, None)

        try:
            proc = subprocess.run(
                cmd,
                input=user,
                capture_output=True,
                text=True,
                timeout=self._timeout,
                check=False,
                env=env,
            )
        except subprocess.TimeoutExpired as exc:
            raise ProviderUnavailable(
                f"claude CLI timed out after {self._timeout}s", kind="timeout"
            ) from exc
        except OSError as exc:  # the executable vanished, lost its permission, no memory or processes
            raise ProviderUnavailable(
                f"claude CLI could not start: {type(exc).__name__}: {exc}", kind="spawn"
            ) from exc

        if proc.returncode != 0:
            message = (f"claude CLI exited {proc.returncode}: "
                       f"{(proc.stderr or proc.stdout or '').strip()[:500]}")
            if proc.returncode < 0:  # killed by a signal (OOM killer, shutdown), not a verdict on the request
                raise ProviderUnavailable(message, kind="killed")
            kind = _unavailable(_envelope_or_none(proc.stdout))
            if kind:
                raise ProviderUnavailable(message, kind=kind)
            raise RuntimeError(message)

        envelope = self._parse_envelope(proc.stdout)
        result_text = self._result_text(envelope)
        payload = _extract_json_object(result_text)

        usage = envelope.get("usage")
        if isinstance(usage, dict):
            self._record_usage(usage, envelope.get("total_cost_usd"), self._model or "cli-default")
        return payload

    # ----------------------- internals -------------------------------

    @staticmethod
    def _parse_envelope(stdout: str) -> dict[str, Any]:
        try:
            data = json.loads(stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"claude CLI did not emit a JSON envelope: {stdout.strip()[:300]}"
            ) from exc
        if not isinstance(data, dict):
            raise RuntimeError("claude CLI JSON envelope was not an object")
        return data

    @staticmethod
    def _result_text(envelope: dict[str, Any]) -> str:
        """Pull the assistant text out of the `--output-format json` envelope.

        The envelope carries `is_error` / `subtype` / `result`. A failed run
        (e.g. "Not logged in") still has a 0 exit code but `is_error: true` and
        the human message in `result` — surface it as a raise so we fall back.
        """
        if envelope.get("is_error") or envelope.get("subtype") not in (None, "success"):
            message = f"claude CLI error: {str(envelope.get('result', envelope))[:300]}"
            kind = _unavailable(envelope)
            if kind:
                raise ProviderUnavailable(message, kind=kind)
            raise RuntimeError(message)
        result = envelope.get("result")
        if not isinstance(result, str) or not result.strip():
            raise RuntimeError("claude CLI envelope had no `result` text")
        return result

    @staticmethod
    def _record_usage(usage: dict[str, Any], total_cost_usd: Any, model: str = "") -> None:
        """Log token usage + bump observability counters (best-effort).

        Mirrors AnthropicProvider._record_usage so the prompt-cache and spend
        story stays visible regardless of which provider rendered the post.
        Counter names are namespaced `claude_cli_*` so dashboards can tell the
        two engines apart."""
        input_tokens = int(usage.get("input_tokens", 0) or 0)
        cache_read = int(usage.get("cache_read_input_tokens", 0) or 0)
        cache_write = int(usage.get("cache_creation_input_tokens", 0) or 0)
        output_tokens = int(usage.get("output_tokens", 0) or 0)

        logger.info(
            "claude-cli usage: input=%d cache_read=%d cache_write=%d output=%d cost_usd=%s",
            input_tokens, cache_read, cache_write, output_tokens, total_cost_usd,
        )

        try:
            from ...observability.metrics import get_quality_metrics
            m = get_quality_metrics()
            m.bump("claude_cli_calls")
            if input_tokens:
                m.bump("claude_cli_input_tokens", input_tokens)
            if cache_read:
                m.bump("claude_cli_cache_read_tokens", cache_read)
            if cache_write:
                m.bump("claude_cli_cache_write_tokens", cache_write)
            if output_tokens:
                m.bump("claude_cli_output_tokens", output_tokens)
        except Exception as exc:  # pragma: no cover — defensive
            logger.debug("usage counter bump skipped: %s", exc)
        try:
            from ...ops.usage import record_call
            # The CLI's total_cost_usd is its own estimate (notional on a
            # subscription login) — recorded as "claude-cli", never as billed.
            record_call(provider="claude-cli", model=model, input_tokens=input_tokens,
                        output_tokens=output_tokens, cache_read_tokens=cache_read,
                        cache_write_tokens=cache_write, cost_usd=total_cost_usd, cost_source="claude-cli")
        except Exception as exc:  # pragma: no cover — defensive
            logger.debug("usage ledger skipped: %s", exc)


#: `api_error` values of the CLI's result envelope that mean the service could
#: not be used right now (`usage_limit_reached`: a plan or spend limit that
#: resets; the CLI's message says when). TLS, credential and gateway sign-in
#: errors are configuration, so they are not listed.
_UNAVAILABLE_API_ERRORS = {
    "connection_failed": "network", "stream_idle_timeout": "network", "no_response": "network",
    "usage_limit_reached": "usage_limit",
}
#: HTTP statuses of the failed API call that mean "try again later".
_UNAVAILABLE_STATUSES = {408: "timeout", 429: "rate_limit", 500: "server_error", 502: "server_error",
                         503: "server_error", 504: "server_error", 529: "overloaded"}
_UNAVAILABLE_TYPES = {"rate_limit_error": "rate_limit", "overloaded_error": "overloaded"}


def _envelope_or_none(stdout: str) -> dict[str, Any] | None:
    try:
        data = json.loads(stdout or "")
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _unavailable(envelope: Mapping[str, Any] | None) -> str:
    """The kind of infrastructure unavailability an error envelope reports, or "".

    Only the envelope's structured fields count (`api_error`, `api_error_status`,
    `api_error_type`), never its prose, and only on an error result. "Not logged
    in" (no status), 401/403, 400 and anything unrecognised return ""."""
    if not envelope or envelope.get("is_error") is not True:
        return ""
    api_error = envelope.get("api_error")
    if isinstance(api_error, str) and api_error in _UNAVAILABLE_API_ERRORS:
        return _UNAVAILABLE_API_ERRORS[api_error]
    status = envelope.get("api_error_status")
    if isinstance(status, int) and not isinstance(status, bool) and status in _UNAVAILABLE_STATUSES:
        return _UNAVAILABLE_STATUSES[status]
    if status is None and envelope.get("api_error_type") in _UNAVAILABLE_TYPES:
        return _UNAVAILABLE_TYPES[str(envelope["api_error_type"])]
    return ""


def _extract_json_object(text: str) -> str:
    """Return the single top-level JSON object embedded in `text`.

    The prompt demands raw JSON, but models occasionally wrap it in ```json
    fences or add a stray sentence. We strip fences, then scan for the first
    balanced `{...}` (brace-counting, quote/escape aware) and return it. The
    caller validates it against the schema, so we only need to isolate the
    object — not understand it.
    """
    s = text.strip()

    # Strip a leading/trailing markdown code fence if present.
    if s.startswith("```"):
        first_nl = s.find("\n")
        if first_nl != -1:
            s = s[first_nl + 1:]
        if s.rstrip().endswith("```"):
            s = s.rstrip()[:-3]
        s = s.strip()

    start = s.find("{")
    if start == -1:
        raise RuntimeError(f"no JSON object in claude CLI result: {text[:200]!r}")

    depth = 0
    in_str = False
    escaped = False
    for i in range(start, len(s)):
        ch = s[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return s[start:i + 1]

    raise RuntimeError(f"unterminated JSON object in claude CLI result: {text[:200]!r}")


__all__ = ["ClaudeCliProvider"]
