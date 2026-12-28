"""Generates tools/*.yaml, tools/*.py and the provider tool list from the live Geonode MCP tools/list.

Run: python scripts/generate_tools.py  (no API key needed: tools/list is public)
"""

import copy
import json
import re
import sys
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).resolve().parent.parent
MCP_URL = "https://mcp.geonode.com/mcp"
AUTHOR = "geonodecom"


def fetch_tools() -> list[dict]:
    response = httpx.post(
        MCP_URL,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
        timeout=30,
    )
    response.raise_for_status()
    for line in response.text.splitlines():
        line = line.removeprefix("data:").strip()
        if line.startswith("{"):
            return json.loads(line)["result"]["tools"]
    sys.exit("tools/list returned no tools")


def resolve(schema: dict, defs: dict) -> dict:
    """Inline every $ref so each Dify parameter carries a self-contained schema."""
    if isinstance(schema, dict):
        if "$ref" in schema:
            target = copy.deepcopy(defs[schema["$ref"].split("/")[-1]])
            rest = {k: v for k, v in schema.items() if k != "$ref"}
            return resolve({**target, **rest}, defs)
        return {k: resolve(v, defs) for k, v in schema.items() if k != "$defs"}
    if isinstance(schema, list):
        return [resolve(item, defs) for item in schema]
    return schema


def non_null(schema: dict) -> dict:
    """Collapse anyOf [X, null] to X, keeping the outer description and default."""
    variants = [v for v in schema.get("anyOf", []) if v.get("type") != "null"]
    if len(variants) == 1:
        outer = {k: v for k, v in schema.items() if k != "anyOf"}
        return {**variants[0], **outer}
    return schema


# Sentences written for MCP clients that connect without a key; a Dify user always saves one first.
KEYLESS_SENTENCES = re.compile(r"\s*(Requires a Geonode account|Without signing in|Connecting a Geonode account)[^.]*\.")


def clean(text: str) -> str:
    """Drop keyless-client sentences and use colons instead of em dashes (our public copy has none)."""
    text = KEYLESS_SENTENCES.sub("", text).replace(" \u2014 ", ": ").replace("\u2014", ":")
    return text.replace("when we receive it", "when Geonode receives it").strip()


def clean_descriptions(node):
    if isinstance(node, dict):
        return {k: clean(v) if k == "description" and isinstance(v, str) else clean_descriptions(v) for k, v in node.items()}
    if isinstance(node, list):
        return [clean_descriptions(v) for v in node]
    return node


def i18n(text: str) -> dict:
    return {"en_US": text}


def first_sentence(text: str) -> str:
    match = re.match(r"(.+?[.!?])(\s|$)", text.strip(), re.S)
    return (match.group(1) if match else text).strip()


WORDS = {"url": "URL", "urls": "URLs", "js": "JavaScript", "id": "ID"}


def humanize(name: str) -> str:
    words = [WORDS.get(w, w) for w in name.split("_")]
    text = " ".join(words)
    return text[0].upper() + text[1:]


# Help text for parameters the server describes only with a schema title such as "Job Id".
FALLBACK_DESCRIPTIONS = {
    "job_id": "The job ID returned when the job started.",
    "job_status": "Only jobs with this status.",
    "output": "Only jobs with this output format.",
    "start_date": "Earliest date to include.",
    "end_date": "Latest date to include.",
    "page": "Result page number.",
    "page_size": "Results per page.",
}


def parameter(name: str, schema: dict, required: bool) -> tuple[dict, str | None]:
    """Return the Dify parameter and the conversion kind the runtime needs."""
    schema = non_null(schema)
    description = schema.get("description") or FALLBACK_DESCRIPTIONS.get(name) or schema.get("title") or humanize(name)
    param = {
        "name": name,
        "type": "string",
        "required": required,
        "label": i18n(humanize(name)),
        "human_description": i18n(first_sentence(description)),
        "llm_description": description,
        "form": "llm",
    }
    kind = None
    json_type = schema.get("type")
    if "enum" in schema:
        param["type"] = "select"
        param["options"] = [{"value": str(v), "label": i18n(str(v))} for v in schema["enum"]]
    elif json_type == "integer" or json_type == "number":
        param["type"] = "number"
        kind = "integer" if json_type == "integer" else None
        if "minimum" in schema:
            param["min"] = schema["minimum"]
        if "maximum" in schema:
            param["max"] = schema["maximum"]
    elif json_type == "boolean":
        param["type"] = "boolean"
    elif json_type in ("array", "object") or "anyOf" in schema:
        kind = "array" if json_type == "array" else "object"
        param["type"] = kind
        param["input_schema"] = schema
        param["llm_description"] = f"{description.rstrip('.')}. Pass a JSON {kind}."
    # No Dify defaults: Dify would then always send them (e.g. render_js=false next to wait_config, which the
    # server rejects). Omitted parameters get the server's own defaults, stated in the description.
    default = schema.get("default")
    if default is not None and not isinstance(default, dict) and "Default" not in param["llm_description"]:
        param["llm_description"] = f"{param['llm_description'].rstrip('.')}. Default: {json.dumps(default)}."
    return param, kind


def build(tool: dict) -> tuple[dict, dict]:
    tool = clean_descriptions(tool)
    schema = tool["inputSchema"]
    defs = schema.get("$defs", {})
    props = schema.get("properties", {})
    required = set(schema.get("required", []))
    wrapper = None
    # Tools like extract take one object (extract_request); expose its fields as separate parameters.
    if len(props) == 1 and next(iter(props)).endswith("_request"):
        wrapper = next(iter(props))
        inner = resolve(props[wrapper], defs)
        props, required = inner.get("properties", {}), set(inner.get("required", []))
    params, kinds = [], {}
    for name, prop in props.items():
        param, kind = parameter(name, resolve(prop, defs), name in required)
        params.append(param)
        if kind:
            kinds[name] = kind
    title = tool.get("annotations", {}).get("title") or humanize(tool["name"])
    manifest = {
        "identity": {"name": tool["name"], "author": AUTHOR, "label": i18n(title)},
        "description": {"human": i18n(first_sentence(tool["description"])), "llm": tool["description"]},
        "parameters": params,
        "extra": {"python": {"source": f"tools/{tool['name']}.py"}},
    }
    return manifest, {"wrapper": wrapper, "kinds": kinds}


PY_TEMPLATE = '''"""Generated by scripts/generate_tools.py: the {name} tool of the Geonode MCP server."""

import geonode_tool

# Imported as a module: Dify's loader takes the one Tool subclass defined in this file's namespace.


class {cls}(geonode_tool.GeonodeMcpTool):
    mcp_name = "{name}"
    wrapper = {wrapper!r}
    kinds = {kinds!r}
'''


def main() -> None:
    tools = fetch_tools()
    tools_dir = ROOT / "tools"
    for old in tools_dir.glob("*"):
        old.unlink()
    names = []
    for tool in tools:
        manifest, runtime = build(tool)
        name = tool["name"]
        names.append(f"tools/{name}.yaml")
        (tools_dir / f"{name}.yaml").write_text(
            yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True, width=1000)
        )
        cls = "".join(part.capitalize() for part in name.split("_")) + "Tool"
        (tools_dir / f"{name}.py").write_text(PY_TEMPLATE.format(name=name, cls=cls, **runtime))
    provider_path = ROOT / "provider" / "geonode.yaml"
    provider = yaml.safe_load(provider_path.read_text())
    provider["tools"] = names
    provider_path.write_text(yaml.safe_dump(provider, sort_keys=False, allow_unicode=True, width=1000))
    print(f"generated {len(names)} tools: {', '.join(t['name'] for t in tools)}")


if __name__ == "__main__":
    main()
