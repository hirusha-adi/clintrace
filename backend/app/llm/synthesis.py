from __future__ import annotations

import json
import logging
import re
import time

from app.core.config import Settings, get_settings
from app.core.logging import pipeline_log, pipeline_stage
from app.llm.providers import LLMProvider, get_llm_provider
from app.safety.citation_validator import validate_synthesis
from app.safety.evidence_rules import check_evidence_sufficiency
from app.safety.prompt_injection import (
    SYSTEM_PROMPT_FORBID_EVIDENCE_INSTRUCTIONS,
    build_evidence_context,
)
from app.safety.red_flags import detect_red_flags
from app.schemas.evidence import EvidencePackage
from app.schemas.query import Citation, SynthesisResult

logger = logging.getLogger(__name__)

MODES_REQUIRING_SUFFICIENCY = {"treatment", "diagnostic", "diagnosis", "contraindication", "dosing"}


class SynthesisService:
    def __init__(
        self,
        settings: Settings | None = None,
        provider: LLMProvider | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.provider = provider or get_llm_provider(self.settings)

    def _build_system_prompt(self, package: EvidencePackage) -> str:
        return (
            f"{SYSTEM_PROMPT_FORBID_EVIDENCE_INSTRUCTIONS}\n\n"
            f"Query mode: {package.mode}\n"
            f"Jurisdiction: {package.jurisdiction}\n"
            "Respond with valid JSON only using this schema:\n"
            "{"
            '"summary": str, '
            '"evidence_based_explanation": str, '
            '"key_points": [str], '
            '"conflicts": [str], '
            '"uncertainties": [str], '
            '"missing_information": [str], '
            '"red_flags": [str], '
            '"suggested_questions_for_a_clinician": [str], '
            '"citations": [{"citation_id": "S1"}], '
            '"limitations": [str]'
            "}"
        )

    def _build_user_prompt(self, package: EvidencePackage) -> str:
        passages: list[tuple[str, str]] = []
        for items in package.lanes.values():
            for item in items:
                passages.append((item.citation_id, item.passage))
        evidence_block = build_evidence_context(passages)
        return (
            f"USER QUESTION (jurisdiction={package.jurisdiction}, mode={package.mode}):\n"
            f"{package.query}\n\n"
            f"EVIDENCE DATA:\n{evidence_block}\n\n"
            "Produce a conservative, citation-backed JSON answer.\n"
            "Use only citation ids that appear in EVIDENCE DATA (e.g. [S1]). "
            "In the citations array, citation_id alone is enough."
        )

    def _parse_json_response(self, raw: str) -> dict:
        text = raw.strip()
        fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if fence:
            text = fence.group(1)
        else:
            start = text.find("{")
            end = text.rfind("}")
            if start >= 0 and end > start:
                text = text[start : end + 1]
        parsed = json.loads(text)
        if not isinstance(parsed, dict):
            raise ValueError("Model response JSON must be an object")
        return self._coerce_synthesis_dict(parsed)

    def _coerce_synthesis_dict(self, parsed: dict) -> dict:
        """Normalize common LLM schema drift before Pydantic validation."""
        list_fields = (
            "key_points",
            "conflicts",
            "uncertainties",
            "missing_information",
            "red_flags",
            "suggested_questions_for_a_clinician",
            "limitations",
            "citations",
        )
        out = dict(parsed)
        for key in list_fields:
            if key not in out or out[key] is None:
                out[key] = []
            elif isinstance(out[key], str):
                text = out[key].strip()
                out[key] = [text] if text else []
            elif not isinstance(out[key], list):
                out[key] = [str(out[key])]
        for key in ("summary", "evidence_based_explanation"):
            if key in out and out[key] is not None and not isinstance(out[key], str):
                out[key] = str(out[key])
        clean_cites: list[dict] = []
        for cite in out.get("citations") or []:
            if isinstance(cite, str):
                clean_cites.append({"citation_id": cite})
            elif isinstance(cite, dict) and cite.get("citation_id"):
                clean_cites.append(cite)
        out["citations"] = clean_cites
        return out

    def _insufficiency_result(self, package: EvidencePackage, detail: str | None) -> SynthesisResult:
        return SynthesisResult(
            summary="Insufficient evidence to generate a safe answer.",
            evidence_based_explanation=detail
            or "The retrieved evidence does not meet minimum requirements.",
            abstained=True,
            abstention_reason=detail,
            limitations=[
                "ClinTrace abstains rather than improvising when minimum evidence requirements are not met.",
            ],
        )

    def synthesize(self, package: EvidencePackage) -> SynthesisResult:
        synth_start = time.perf_counter()
        pipeline_log(
            logger,
            "synthesize.start",
            "Synthesis started",
            event="start",
            mode=package.mode,
            jurisdiction=package.jurisdiction,
            evidence_sufficiency=package.evidence_sufficiency,
            evidence_chunks=sum(len(v) for v in package.lanes.values()),
            llm_provider=self.settings.llm_provider,
            llm_model=self.settings.llm_model,
            generation_available=self.settings.generation_available,
        )

        with pipeline_stage(logger, "synthesize.red_flags", "Red-flag scan") as flag_ctx:
            red_flags = detect_red_flags(package.query, self.settings)
            flag_ctx.update(
                {
                    "escalate": red_flags.escalate,
                    "rule_ids": red_flags.rule_ids,
                    "messages": len(red_flags.messages),
                }
            )

        if package.clarification_required:
            pipeline_log(
                logger,
                "synthesize.complete",
                "Synthesis abstained: clarification required",
                event="complete",
                abstained=True,
                abstention_reason="clarification_required",
                latency_ms=(time.perf_counter() - synth_start) * 1000,
            )
            return SynthesisResult(
                summary="More information is needed before a safe answer can be provided.",
                missing_information=package.clarification_questions,
                abstained=True,
                abstention_reason="clarification_required",
                red_flags=red_flags.messages,
                emergency_escalation=red_flags.escalate,
                emergency_number=red_flags.emergency_number if red_flags.escalate else None,
            )

        if package.mode in MODES_REQUIRING_SUFFICIENCY:
            with pipeline_stage(
                logger, "synthesize.sufficiency", "Minimum evidence gate"
            ) as suf_ctx:
                sufficiency = check_evidence_sufficiency(package)
                suf_ctx.update(
                    {
                        "sufficient": sufficiency.sufficient,
                        "status": sufficiency.status,
                        "reasons": sufficiency.reasons,
                    }
                )
            if not sufficiency.sufficient:
                result = self._insufficiency_result(package, sufficiency.detail)
                result.red_flags = red_flags.messages
                result.emergency_escalation = red_flags.escalate
                result.emergency_number = (
                    red_flags.emergency_number if red_flags.escalate else None
                )
                pipeline_log(
                    logger,
                    "synthesize.complete",
                    "Synthesis abstained: insufficient evidence",
                    event="complete",
                    abstained=True,
                    abstention_reason="insufficient_evidence",
                    detail=sufficiency.detail,
                    latency_ms=(time.perf_counter() - synth_start) * 1000,
                )
                return result

        if not self.settings.generation_available:
            pipeline_log(
                logger,
                "synthesize.complete",
                "Synthesis abstained: LLM disabled",
                event="complete",
                abstained=True,
                abstention_reason="llm_disabled",
                latency_ms=(time.perf_counter() - synth_start) * 1000,
            )
            return SynthesisResult(
                summary="Retrieval completed. LLM synthesis is disabled.",
                abstained=True,
                abstention_reason="llm_disabled",
                limitations=["Enable an LLM provider to generate narrative synthesis."],
                red_flags=red_flags.messages,
            )

        with pipeline_stage(logger, "synthesize.prompt", "Build generation prompts") as prompt_ctx:
            system_prompt = self._build_system_prompt(package)
            user_prompt = self._build_user_prompt(package)
            prompt_ctx.update(
                {
                    "system_chars": len(system_prompt),
                    "user_chars": len(user_prompt),
                    "evidence_citations": [
                        item.citation_id for items in package.lanes.values() for item in items
                    ],
                }
            )

        try:
            with pipeline_stage(
                logger,
                "synthesize.llm",
                "Local LLM generation",
                provider=self.settings.llm_provider,
                model=self.settings.llm_model,
            ) as llm_ctx:
                raw = self.provider.generate(system_prompt, user_prompt)
                llm_ctx["response_chars"] = len(raw or "")
            with pipeline_stage(logger, "synthesize.parse", "Parse model JSON") as parse_ctx:
                parsed = self._parse_json_response(raw)
                synthesis = SynthesisResult.model_validate(parsed)
                parse_ctx["keys"] = sorted(parsed.keys())
        except Exception as exc:
            logger.exception("Synthesis generation failed")
            pipeline_log(
                logger,
                "synthesize.complete",
                "Synthesis abstained: generation failed",
                level=logging.ERROR,
                event="complete",
                abstained=True,
                abstention_reason="generation_failed",
                error=str(exc),
                latency_ms=(time.perf_counter() - synth_start) * 1000,
            )
            return SynthesisResult(
                summary="Unable to generate a validated synthesis.",
                abstained=True,
                abstention_reason="generation_failed",
                limitations=[str(exc)],
                red_flags=red_flags.messages,
                emergency_escalation=red_flags.escalate,
                emergency_number=red_flags.emergency_number if red_flags.escalate else None,
            )

        with pipeline_stage(
            logger, "synthesize.validate", "Citation validation"
        ) as validation_ctx:
            validation = validate_synthesis(synthesis, package)
            validation_ctx.update(
                {
                    "valid": validation.valid,
                    "errors": validation.errors,
                    "warnings": validation.warnings,
                    "submitted_citations": len(synthesis.citations),
                }
            )

        if not validation.valid or validation.sanitized is None:
            pipeline_log(
                logger,
                "synthesize.complete",
                "Synthesis abstained: citation validation failed",
                event="complete",
                abstained=True,
                abstention_reason="validation_failed",
                validation_errors=validation.errors,
                latency_ms=(time.perf_counter() - synth_start) * 1000,
            )
            return SynthesisResult(
                summary="Generated synthesis failed citation validation.",
                abstained=True,
                abstention_reason="validation_failed",
                validation_errors=validation.errors,
                limitations=validation.errors,
                red_flags=red_flags.messages,
                emergency_escalation=red_flags.escalate,
                emergency_number=red_flags.emergency_number if red_flags.escalate else None,
            )

        final = validation.sanitized
        if validation.warnings:
            final.validation_errors = list(
                dict.fromkeys([*final.validation_errors, *validation.warnings])
            )
        if red_flags.messages:
            final.red_flags = list(dict.fromkeys([*final.red_flags, *red_flags.messages]))
        final.emergency_escalation = red_flags.escalate
        final.emergency_number = red_flags.emergency_number if red_flags.escalate else None

        if not final.citations:
            final.citations = [
                Citation(
                    citation_id=item.citation_id,
                    document_id=item.document_id,
                    chunk_id=item.chunk_id,
                    title=item.title,
                    source_url=item.source_url,
                    source_name=item.source_name,
                )
                for items in package.lanes.values()
                for item in items[:3]
            ]
            pipeline_log(
                logger,
                "synthesize.citations",
                "Filled citations from evidence package",
                event="complete",
                citation_count=len(final.citations),
            )

        pipeline_log(
            logger,
            "synthesize.complete",
            "Synthesis completed",
            event="complete",
            abstained=False,
            citation_count=len(final.citations),
            key_points=len(final.key_points),
            uncertainties=len(final.uncertainties),
            emergency_escalation=final.emergency_escalation,
            summary_preview=" ".join(final.summary.split())[:160],
            repair_warnings=len(validation.warnings),
            latency_ms=(time.perf_counter() - synth_start) * 1000,
        )
        return final

    def synthesize_stream(self, package: EvidencePackage):
        """Yield progressive synthesis events: thinking, token, then synthesis."""
        synth_start = time.perf_counter()
        pipeline_log(
            logger,
            "synthesize.start",
            "Streaming synthesis started",
            event="start",
            mode=package.mode,
            jurisdiction=package.jurisdiction,
            evidence_sufficiency=package.evidence_sufficiency,
            evidence_chunks=sum(len(v) for v in package.lanes.values()),
            llm_provider=self.settings.llm_provider,
            llm_model=self.settings.llm_model,
            streaming=True,
        )

        red_flags = detect_red_flags(package.query, self.settings)

        if package.clarification_required:
            result = SynthesisResult(
                summary="More information is needed before a safe answer can be provided.",
                missing_information=package.clarification_questions,
                abstained=True,
                abstention_reason="clarification_required",
                red_flags=red_flags.messages,
                emergency_escalation=red_flags.escalate,
                emergency_number=red_flags.emergency_number if red_flags.escalate else None,
            )
            yield {"type": "synthesis", "synthesis": result.model_dump()}
            return

        if package.mode in MODES_REQUIRING_SUFFICIENCY:
            sufficiency = check_evidence_sufficiency(package)
            if not sufficiency.sufficient:
                result = self._insufficiency_result(package, sufficiency.detail)
                result.red_flags = red_flags.messages
                result.emergency_escalation = red_flags.escalate
                result.emergency_number = (
                    red_flags.emergency_number if red_flags.escalate else None
                )
                yield {"type": "synthesis", "synthesis": result.model_dump()}
                return

        if not self.settings.generation_available:
            result = SynthesisResult(
                summary="Retrieval completed. LLM synthesis is disabled.",
                abstained=True,
                abstention_reason="llm_disabled",
                limitations=["Enable an LLM provider to generate narrative synthesis."],
                red_flags=red_flags.messages,
            )
            yield {"type": "synthesis", "synthesis": result.model_dump()}
            return

        system_prompt = self._build_system_prompt(package)
        user_prompt = self._build_user_prompt(package)
        pipeline_log(
            logger,
            "synthesize.prompt",
            "Build generation prompts",
            event="complete",
            system_chars=len(system_prompt),
            user_chars=len(user_prompt),
        )

        raw_parts: list[str] = []
        try:
            stream_fn = getattr(self.provider, "generate_stream", None)
            if stream_fn is None:
                raw = self.provider.generate(system_prompt, user_prompt)
                raw_parts.append(raw)
                yield {"type": "token", "text": raw}
            else:
                for chunk in stream_fn(system_prompt, user_prompt):
                    kind = chunk.get("type")
                    text = chunk.get("text") or ""
                    if not text:
                        continue
                    if kind == "thinking":
                        yield {"type": "thinking", "text": text}
                    else:
                        raw_parts.append(text)
                        yield {"type": "token", "text": text}
            raw = "".join(raw_parts)
            parsed = self._parse_json_response(raw)
            synthesis = SynthesisResult.model_validate(parsed)
        except Exception as exc:
            logger.exception("Streaming synthesis generation failed")
            result = SynthesisResult(
                summary="Unable to generate a validated synthesis.",
                abstained=True,
                abstention_reason="generation_failed",
                limitations=[str(exc)],
                red_flags=red_flags.messages,
                emergency_escalation=red_flags.escalate,
                emergency_number=red_flags.emergency_number if red_flags.escalate else None,
            )
            yield {"type": "synthesis", "synthesis": result.model_dump()}
            return

        validation = validate_synthesis(synthesis, package)
        if not validation.valid or validation.sanitized is None:
            result = SynthesisResult(
                summary="Generated synthesis failed citation validation.",
                abstained=True,
                abstention_reason="validation_failed",
                validation_errors=validation.errors,
                limitations=validation.errors,
                red_flags=red_flags.messages,
                emergency_escalation=red_flags.escalate,
                emergency_number=red_flags.emergency_number if red_flags.escalate else None,
            )
            yield {"type": "synthesis", "synthesis": result.model_dump()}
            return

        final = validation.sanitized
        if validation.warnings:
            final.validation_errors = list(
                dict.fromkeys([*final.validation_errors, *validation.warnings])
            )
        if red_flags.messages:
            final.red_flags = list(dict.fromkeys([*final.red_flags, *red_flags.messages]))
        final.emergency_escalation = red_flags.escalate
        final.emergency_number = red_flags.emergency_number if red_flags.escalate else None
        if not final.citations:
            final.citations = [
                Citation(
                    citation_id=item.citation_id,
                    document_id=item.document_id,
                    chunk_id=item.chunk_id,
                    title=item.title,
                    source_url=item.source_url,
                    source_name=item.source_name,
                )
                for items in package.lanes.values()
                for item in items[:3]
            ]

        pipeline_log(
            logger,
            "synthesize.complete",
            "Streaming synthesis completed",
            event="complete",
            abstained=False,
            citation_count=len(final.citations),
            latency_ms=(time.perf_counter() - synth_start) * 1000,
        )
        yield {"type": "synthesis", "synthesis": final.model_dump()}
