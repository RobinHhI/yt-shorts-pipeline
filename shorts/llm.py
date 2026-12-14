from __future__ import annotations

from .config import Settings


def structured(cfg: Settings, system: str, user: str, schema: dict, tool_name: str,
               max_tokens: int = 4000) -> dict:
    """Appelle Claude avec un outil unique forcé : la sortie respecte le schéma JSON."""
    if not cfg.anthropic_api_key:
        raise RuntimeError("ANTHROPIC_API_KEY manquante (ou utiliser --dry-run).")
    from anthropic import Anthropic

    client = Anthropic(api_key=cfg.anthropic_api_key)
    resp = client.messages.create(
        model=cfg.anthropic_model,
        max_tokens=max_tokens,
        system=system,
        tools=[{
            "name": tool_name,
            "description": "Renvoie le résultat structuré demandé.",
            "input_schema": schema,
        }],
        tool_choice={"type": "tool", "name": tool_name},
        messages=[{"role": "user", "content": user}],
    )
    for block in resp.content:
        if block.type == "tool_use" and block.name == tool_name:
            return dict(block.input)
    raise RuntimeError("Réponse du LLM sans sortie structurée.")
