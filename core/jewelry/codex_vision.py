from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from .ai_providers.codex_cli import discover_codex_models
from .vision import (
    DEFAULT_CODEX_VISION_EFFORT,
    DEFAULT_CODEX_VISION_MODEL,
    PROMPT,
    PreparedVision,
    ProviderResult,
    VisionExecutionError,
    content_hash,
    reply_schema,
    run_owned_process,
    vision_recipe,
)
from .visual_models import VisionRecipe, VisionReply, VisionUsage

SUPPORTED_MODELS = frozenset(discover_codex_models()) | {
    DEFAULT_CODEX_VISION_MODEL,
    "gpt-6.1-sol",
}

OPTIONS = {
    "model_provider": "sunny_vision_codex",
    "model_providers.sunny_vision_codex.name": "OpenAI",
    "model_providers.sunny_vision_codex.base_url": "https://chatgpt.com/backend-api/codex",
    "model_providers.sunny_vision_codex.wire_api": "responses",
    "model_providers.sunny_vision_codex.requires_openai_auth": True,
    "model_providers.sunny_vision_codex.request_max_retries": 0,
    "model_providers.sunny_vision_codex.stream_max_retries": 0,
    "model_providers.sunny_vision_codex.supports_websockets": False,
    "model_providers.sunny_vision_codex.stream_idle_timeout_ms": 90_000,
    "forced_login_method": "chatgpt",
    "model_reasoning_effort": DEFAULT_CODEX_VISION_EFFORT,
    "approval_policy": "never",
    "web_search": "disabled",
    "project_doc_max_bytes": 0,
    "features.shell_tool": False,
    "features.view_image": False,
    "features.multi_agent": False,
    "features.apps": False,
    "features.hooks": False,
    "features.plugins": False,
    "features.image_generation": False,
    "features.skill_search": False,
    "features.skill_mcp_dependency_install": False,
    "features.shell_snapshot": False,
    "memories.generate_memories": False,
    "memories.use_memories": False,
    "history.persistence": "none",
    "hide_agent_reasoning": True,
}


class CodexVisionProvider:
    def __init__(
        self,
        executable: Path,
        model: str = DEFAULT_CODEX_VISION_MODEL,
        reasoning_effort: str = DEFAULT_CODEX_VISION_EFFORT,
    ):
        self.executable = executable.resolve(strict=True)
        if not self.executable.is_file() or (
            os.name == "nt" and self.executable.suffix.casefold() not in {".exe", ".cmd", ".ps1"}
        ):
            raise ValueError("Lượt thử dùng Codex CLI native đã được xác minh trên PC.")
        allowed = SUPPORTED_MODELS | set(discover_codex_models())
        if not isinstance(model, str) or model not in allowed:
            raise VisionExecutionError("unsupported_model")
        self.model = model
        self.reasoning_effort = (
            str(reasoning_effort or DEFAULT_CODEX_VISION_EFFORT).strip()
            or DEFAULT_CODEX_VISION_EFFORT
        )

    def recipe(self) -> VisionRecipe:
        return vision_recipe(self.model)

    def command(
        self, prepared: PreparedVision, schema: Path, response: Path
    ) -> list[str]:
        command = self.text_command(prepared.folder, schema, response)[:-1]
        for path in prepared.frames:
            command.extend(["--image", str(path)])
        return [*command, "-"]

    def text_command(self, folder: Path, schema: Path, response: Path) -> list[str]:
        command = [
            str(self.executable),
            "exec",
            "--ignore-user-config",
            "--strict-config",
            "--ephemeral",
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            "--model",
            self.model,
            "--color",
            "never",
            "--json",
            "--output-schema",
            str(schema),
            "--output-last-message",
            str(response),
            "--cd",
            str(folder),
        ]
        opts = dict(OPTIONS)
        opts["model_reasoning_effort"] = self.reasoning_effort
        for key, value in opts.items():
            command.extend(["-c", f"{key}={json.dumps(value)}"])
        return [*command, "-"]

    def read(self, prepared: PreparedVision, deadline: float) -> ProviderResult:
        if prepared.input.recipe != self.recipe():
            raise VisionExecutionError("unsupported_model")
        hashes = [content_hash(path, deadline) for path in prepared.frames]
        if hashes != [frame.media.sha256 for frame in prepared.input.frames]:
            raise VisionExecutionError("source_changed")
        schema = prepared.folder / "response.schema.json"
        response = prepared.folder / "reply.pending.json"
        schema_bytes = json.dumps(
            reply_schema(), sort_keys=True, separators=(",", ":")
        ).encode()
        if (
            hashlib.sha256(schema_bytes).hexdigest()
            != prepared.input.recipe.response_schema_hash
        ):
            raise VisionExecutionError("invalid_response")
        with schema.open("xb") as stream:
            stream.write(schema_bytes)
        environment = os.environ.copy()
        for name in tuple(environment):
            if name.startswith(("OPENAI_", "AZURE_OPENAI_", "OTEL_")) or name in {
                "CODEX_API_KEY",
                "CODEX_ACCESS_TOKEN",
                "CODEX_AUTH_TOKEN",
            }:
                environment.pop(name)
        environment.update(NO_COLOR="1", RUST_LOG="error")
        timestamps = ", ".join(
            f"{i}: {frame.source_time_us}us"
            for i, frame in enumerate(prepared.input.frames, 1)
        )
        prompt = f"{PROMPT}\nCó {len(hashes)} ảnh. Chỉ số và mốc nguồn: {timestamps}.\n"
        try:
            code, stdout, stderr = run_owned_process(
                self.command(prepared, schema, response),
                deadline=deadline,
                stdin=prompt.encode("utf-8"),
                environment=environment,
                cwd=prepared.folder,
            )
            if code:
                detail = (stdout + stderr).decode("utf-8", errors="replace").lower()
                if any(
                    value in detail
                    for value in (
                        "not logged in",
                        "unauthorized",
                        "authentication",
                        "401",
                    )
                ):
                    raise VisionExecutionError("authentication_required")
                if any(
                    value in detail
                    for value in ("quota", "rate_limit", "429", "credits")
                ):
                    raise VisionExecutionError("quota_exceeded")
                raise VisionExecutionError("network_error")
            if (
                len(stdout) > 4_000_000
                or not response.is_file()
                or response.stat().st_size > 512_000
            ):
                raise VisionExecutionError("invalid_response")
            events = [json.loads(line) for line in stdout.splitlines() if line.strip()]
            completed = [
                event for event in events if event.get("type") == "turn.completed"
            ]
            started = [event for event in events if event.get("type") == "turn.started"]
            items = [
                event["item"]
                for event in events
                if event.get("type") == "item.completed"
            ]
            started_items = [
                event["item"] for event in events if event.get("type") == "item.started"
            ]
            messages = [
                item["text"] for item in items if item.get("type") == "agent_message"
            ]
            if (
                len(started) != 1
                or len(completed) != 1
                or len(messages) != 1
                or any(
                    item.get("type") not in {"agent_message", "reasoning"}
                    for item in [*items, *started_items]
                )
                or any(
                    event.get("type") in {"error", "turn.failed"} for event in events
                )
            ):
                raise VisionExecutionError("invalid_response")
            reply = VisionReply.model_validate_json(response.read_bytes())
            if reply != VisionReply.model_validate_json(messages[0]):
                raise VisionExecutionError("invalid_response")
            usage = completed[0].get("usage", {})
            return ProviderResult(
                reply=reply,
                usage=VisionUsage(
                    input_tokens=usage.get("input_tokens"),
                    output_tokens=usage.get("output_tokens"),
                ),
                proof={"image_hashes": hashes, "completed_turns": 1, "tool_calls": 0},
            )
        finally:
            response.unlink(missing_ok=True)
