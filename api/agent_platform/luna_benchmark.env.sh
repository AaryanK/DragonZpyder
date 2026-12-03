# Source this file in an isolated development/test shell, not in production.
# This sets model selection only; existing credentials, authority and budget gates remain required.
if [ "${RAILWAY_ENVIRONMENT_NAME:-}" = production ]; then
    printf '%s\n' 'Refusing to load the Luna benchmark profile in production.' >&2
    return 1
fi
export DRAGONZPYDER_AGENT_MODEL_ID=openai/gpt-6-luna
export DRAGONZPYDER_RUNTIME_ALLOWED_MODELS=openai/gpt-6-luna,openai/gpt-oss-120b
export DRAGONZPYDER_AGENT_ANALYST_MODEL_ID=openai/gpt-6-luna
export DRAGONZPYDER_AGENT_VERIFIER_MODEL_ID=openai/gpt-6-luna
export DRAGONZPYDER_AGENT_RESEARCHER_MODEL_ID=openai/gpt-6-luna
export DRAGONZPYDER_AGENT_BUILDER_MODEL_ID=openai/gpt-6-luna
export DRAGONZPYDER_AGENT_FAST_MODEL_ID=openai/gpt-6-luna
export DRAGONZPYDER_AGENT_REASONING_MODEL_ID=openai/gpt-6-luna
export DRAGONZPYDER_ADAPTIVE_ROUTING_ENABLED=0
export DRAGONZPYDER_DECISION_SHADOW_ENABLED=0
