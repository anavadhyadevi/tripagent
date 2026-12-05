"""Tool schemas, argument validation, risk metadata, and dispatch."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Callable
from pydantic import ValidationError, create_model


@dataclass
class Tool:
    """A callable tool exposed to an LLM through a JSON schema."""
    name: str
    description: str
    schema: dict[str, Any]
    executor: Callable[[dict[str, Any]], dict[str, Any]]
    risk: str = "safe"
    risk_for: Callable[[dict[str, Any], Any], str] | None = None


class ToolRegistry:
    """Validate tool arguments before any executor is allowed to run."""
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Tool already registered: {tool.name}")
        self._tools[tool.name] = tool

    def schemas(self) -> list[dict[str, Any]]:
        return [{"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.schema}} for t in self._tools.values()]

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def dispatch(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        tool = self._tools.get(name)
        if tool is None:
            return {"ok": False, "summary": f"Unknown tool {name}", "error": "unknown_tool", "hint": "Choose one of the registered tools."}
        try:
            self._validate(tool.schema, args)
            result = tool.executor(args)
            if isinstance(result, dict) and isinstance(result.get("ok"), bool):
                return result
            return {"ok": True, "summary": "Tool completed", "data": result}
        except (TypeError, ValueError, ValidationError, KeyError) as exc:
            return {"ok": False, "summary": f"{tool.name} could not run", "error": str(exc), "hint": "Check arguments and current trip state, then retry."}
        except Exception as exc:
            return {"ok": False, "summary": f"{tool.name} failed", "error": str(exc), "hint": "Try a different tool or ask the user for more information."}

    @staticmethod
    def _validate(schema: dict[str, Any], args: dict[str, Any]) -> None:
        if not isinstance(args, dict):
            raise ValueError("Tool arguments must be a JSON object")
        required = schema.get("required", [])
        missing = [key for key in required if key not in args]
        extras = [key for key in args if key not in schema.get("properties", {})]
        if missing or extras:
            raise ValueError(f"Invalid arguments; missing={missing}, unexpected={extras}")
        for key, value in args.items():
            expected = schema["properties"][key].get("type")
            valid = {"string": lambda x: isinstance(x, str), "integer": lambda x: isinstance(x, int) and not isinstance(x, bool), "number": lambda x: isinstance(x, (int, float)), "array": lambda x: isinstance(x, list), "object": lambda x: isinstance(x, dict), "boolean": lambda x: isinstance(x, bool)}.get(expected, lambda x: True)
            if not valid(value):
                raise ValueError(f"{key} must be {expected}")
