"""QA-selected final Shot prose; no transport, mutation or template fallback."""

import hashlib

from ai_video.errors import AiVideoError, ErrorCode
from ai_video.production._remote_video_native_prompt import is_automatic_prose

AUTHORED_GRAMMAR_SUFFIX = "-authored-v2"
JIMENG_AUTHORED_GRAMMARS = frozenset({
    "jimeng-text-to-video-authored-v2",
    "jimeng-frame-conditioned-authored-v2",
    "jimeng-explicit-reference-authored-v2",
})
JIMENG_GRAMMARS = JIMENG_AUTHORED_GRAMMARS | frozenset({
    "jimeng-text-to-video-v1",
    "jimeng-frame-conditioned-v1",
    "jimeng-explicit-reference-v1",
})
FINAL_TEXT_PATH = "generation_recipe.expressions.native_text_mapping"
# endpoint: (where each owner-issued fact was authored, controls its facts express)
_CAUSAL_ENDPOINTS = {
    "open_state": ("continuity_transition_policy.causal_state_changes.{}.target_open",
                   ("generation_intent.open_state.state_hash",)),
    "close_state": ("generation_intent.close_causal_facts.{}",
                    ("generation_intent.close_state.state_hash", "generation_intent.close_causal_facts")),
}


def has_authored_text(bound):
    recipe = bound.generation_recipe
    return recipe is not None and any(
        item.stage == "raw_generation" and item.level != "diagnostic"
        and item.native_text_mapping is not None for item in recipe.expressions)


def lacks_authored_text(bound, text):
    """New requests carry the author's mapped final text; the listing is replay-only."""
    return not has_authored_text(bound) or is_automatic_prose(text)


def missing_authored_text_error():
    return AiVideoError(code=ErrorCode.VIDEO_REQUEST_INVALID,
        user_message="Jimeng needs the author's final text, not the automatic field listing: write the "
            f"Shot text, map it in {FINAL_TEXT_PATH} and prepare a new request.",
        technical_detail=f"PROMPT_EXPRESSION_UNSUPPORTED: {FINAL_TEXT_PATH}", retryable=False)


def _causal_expression(bound, requirement, text, opening_expression):
    """A typed endpoint is expressed only when the text quotes each owner-issued fact."""
    from ai_video.production._causal_state_expression import causal_endpoint_facts

    controls, missing = set(), []
    for endpoint, (fact_path, expressed) in _CAUSAL_ENDPOINTS.items():
        if getattr(requirement.generation_intent, endpoint).kind.value != "typed_hash":
            continue
        try:
            facts = causal_endpoint_facts(requirement, bound, endpoint=endpoint,
                opening_expression=opening_expression)
        except (AttributeError, TypeError, ValueError):
            missing.append(f"generation_intent.{endpoint}")
            continue
        controls.update(expressed)
        missing.extend(fact_path.format(dimension.value) for dimension, fact in facts if fact not in text)
    return controls, missing


def compile_authored_text(bound, requirement, *, continuity_expression=None):
    from ai_video.production._causal_state_expression import native_recipe_expression_view
    from ai_video.production.generation_recipe import expression_errors
    from ai_video.production.seedance_native_prompt import (
        SeedanceNativePromptBinding, _authored_final_prompt, _expression_unsupported,
    )

    text = requirement.target_shot.intent
    binding = SeedanceNativePromptBinding(
        provider_bound_request_hash=bound.provider_bound_request_hash,
        prompt_text=text, prompt_sha256=hashlib.sha256(text.encode()).hexdigest(),
        source_evidence_sha256=requirement.target_shot.content_hash)
    # Scalar QA mappings cannot replace the canonical causal endpoint owner.
    causal_controls, issues = _causal_expression(bound, requirement, text, continuity_expression)
    if issues:
        return _expression_unsupported(bound, requirement, issues, binding=binding)
    native, issues = _authored_final_prompt(binding, bound, requirement,
        continuity_expression=continuity_expression)
    if not issues:
        controls = tuple(sorted({*native.expressed_control_paths, *causal_controls}))
        native = native.model_copy(update={"expressed_control_paths": controls})
        issues = expression_errors(native_recipe_expression_view(bound.generation_recipe, requirement,
            controls), requirement, text, controls)
    if issues:
        return _expression_unsupported(bound, requirement, issues, binding=binding)
    return native
