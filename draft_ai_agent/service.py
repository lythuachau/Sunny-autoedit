from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .applier import DraftPlanApplier
from .capcut_sfx_catalog import CapCutSfxCatalogScanner
from .config import AgentSettings
from .custom_sfx_library import CustomSfxLibraryScanner
from .draft_store import DraftStore
from .extractor import DraftExtractor
from .labeling import StyleLabeler
from .material_catalog import (
    CatalogMaterial, MaterialCatalog, MaterialCatalogView, MaterialImportRequest,
    MaterialImportResponse, MaterialReviewRequest, MaterialType,
)
from .planner import EditPlanner
from .schemas import (
    AgentContext,
    AgentEditRequest,
    AgentEditResponse,
    ApplyPlanRequest,
    ApplyPlanResponse,
    CapCutSfxCatalogScanRequest,
    CapCutSfxCatalogScanResponse,
    CustomSfxLibraryScanRequest,
    CustomSfxLibraryScanResponse,
    DatasetBuildRequest,
    DatasetBuildResponse,
    DraftSummary,
    EditPlan,
    ModelStatus,
    PlanRequest,
    TextSfxAgentRequest,
    TextSfxAgentResponse,
    TrainRequest,
    TrainResponse,
    resolve_path,
)
from .training import StyleTrainer


class DraftAIAgent:
    def __init__(self, settings: AgentSettings | None = None, store: DraftStore | None = None):
        self.settings = settings or AgentSettings()
        self.store = store or DraftStore()
        self.labeler = StyleLabeler()
        self.extractor = DraftExtractor(self.store, self.labeler, self.settings)
        self.trainer = StyleTrainer(self.settings, self.extractor)
        self.materials = MaterialCatalog(self.settings.material_catalog_path)

    def import_materials(self, request: MaterialImportRequest) -> MaterialImportResponse:
        return self.materials.import_results(request)

    def list_materials(self, kind: MaterialType | None = None, query: str = "", limit: int = 100) -> MaterialCatalogView:
        return self.materials.list_materials(kind, query, limit)

    def review_material(self, kind: MaterialType, resource_id: str, request: MaterialReviewRequest) -> CatalogMaterial:
        return self.materials.review(kind, resource_id, request)

    def build_dataset(self, request: DatasetBuildRequest) -> DatasetBuildResponse:
        self.settings.ensure_directories()
        root = resolve_path(request.draft_root, self.settings.draft_root)
        output = resolve_path(request.output_path, self.settings.dataset_path)
        return self.extractor.build_dataset(root, output)

    def train(self, request: TrainRequest) -> TrainResponse:
        root = resolve_path(request.draft_root, self.settings.draft_root)
        dataset = resolve_path(request.dataset_path, self.settings.dataset_path)
        model = resolve_path(request.model_path, self.settings.model_path)
        return self.trainer.train(
            draft_root=root,
            dataset_path=dataset,
            model_path=model,
            rebuild_dataset=request.rebuild_dataset,
        )

    def scan_capcut_sfx_catalog(
        self,
        request: CapCutSfxCatalogScanRequest,
    ) -> CapCutSfxCatalogScanResponse:
        cache_root = resolve_path(
            request.cache_root,
            self.settings.capcut_cache_root,
        )
        dataset = resolve_path(
            request.dataset_path,
            self.settings.dataset_path,
        )
        output = resolve_path(
            request.output_path,
            self.settings.sfx_catalog_path,
        )
        return CapCutSfxCatalogScanner(cache_root).scan(dataset, output)

    def scan_custom_sfx_library(
        self,
        request: CustomSfxLibraryScanRequest,
    ) -> CustomSfxLibraryScanResponse:
        library_root = resolve_path(
            request.library_root,
            self.settings.custom_sfx_root,
        )
        output = resolve_path(
            request.output_path,
            self.settings.custom_sfx_catalog_path,
        )
        return CustomSfxLibraryScanner(library_root).scan(output)

    def analyze(self, draft_path: str) -> DraftSummary:
        return self.extractor.summarize(draft_path)

    def plan(self, request: PlanRequest) -> EditPlan:
        if request.configuration is not None:
            raise ValueError("Dùng job-context → job-decide để lập kế hoạch với cấu hình đã xác nhận")
        self._require_model()
        planner = EditPlanner(
            self.settings.model_path,
            self.store,
            self.extractor,
            self.labeler,
            request.configuration,
        )
        return planner.create_plan(
            request.draft_path,
            request.style_id,
            request.instruction,
        )

    def apply(self, request: ApplyPlanRequest) -> ApplyPlanResponse:
        self._require_model()
        applier = DraftPlanApplier(self.settings, self.store)
        return applier.apply(request.plan, request.output_path)

    def edit(self, request: AgentEditRequest) -> AgentEditResponse:
        analysis = self.analyze(request.draft_path)
        plan = self.plan(
            PlanRequest(
                draft_path=request.draft_path,
                style_id=request.style_id,
                instruction=request.instruction,
            )
        )
        application = None
        if not request.dry_run:
            application = self.apply(
                ApplyPlanRequest(plan=plan, output_path=request.output_path)
            )
        return AgentEditResponse(
            analysis=analysis,
            plan=plan,
            application=application,
        )

    def text_sfx(
        self,
        request: TextSfxAgentRequest,
        progress_callback: Callable[[str], None] | None = None,
    ) -> TextSfxAgentResponse:
        self._require_model()
        if progress_callback is not None:
            engine = "Quyết định ChatGPT/Codex" if request.agent_decisions is not None else "Luật local"
            progress_callback(f"{engine}: đang đọc và phân tích cấu trúc draft...")
        analysis = self.analyze(request.draft_path)
        if progress_callback is not None:
            progress_callback(
                f"Đã đọc draft: {analysis.duration_us / 1_000_000:.1f}s, "
                f"{analysis.segment_counts.get('text', 0)} text."
            )
        planner = EditPlanner(
            self.settings.model_path,
            self.store,
            self.extractor,
            self.labeler,
            request.configuration,
        )
        plan, decisions, context_decisions = planner.create_text_sfx_plan(
            request.draft_path,
            request.style_id,
            request.instruction,
            request.minimum_confidence,
            request.maximum_sfx,
            request.agent_decisions,
            progress_callback,
        )
        if request.configuration is not None:
            from .configured_editing import apply_configuration_to_plan
            from .style_configuration import ClipConfiguration
            from .utils import json_fingerprint
            if request.agent_decisions.configuration_fingerprint != json_fingerprint(request.configuration):
                raise ValueError("Quyết định không khớp cấu hình lần dựng")
            _, content = self.store.load(request.draft_path)
            plan = apply_configuration_to_plan(plan, content, ClipConfiguration.model_validate(request.configuration),
                                               request.agent_decisions, StyleTrainer.load_model(self.settings.model_path))
            plan.configuration = request.configuration
            from collections import Counter
            counts = Counter(a.text_segment_id for a in plan.sfx)
            animations = {a.segment_id: a for a in plan.text_animations}
            retained_decisions, seen = [], Counter()
            for action in plan.sfx:
                original = next((d for d in decisions if d.text_segment_id == action.text_segment_id and d.template_key == action.template_key), None)
                if original is None:
                    continue
                fx = animations.get(action.text_segment_id)
                retained_decisions.append(original.model_copy(update={"sfx_start_us": action.start_us, "sfx_index": seen[action.text_segment_id],
                    "sfx_count": counts[action.text_segment_id], "animation_key": fx.animation_key if fx else None, "animation_phase": fx.phase if fx else None}))
                seen[action.text_segment_id] += 1
            decisions = retained_decisions
            context_decisions = [d.model_copy(update={"planned_sfx_count": counts[d.text_segment_id]}) for d in context_decisions]
        application = None
        if request.apply:
            if progress_callback is not None:
                progress_callback("Đang tạo clone và ghi Text FX/SFX vào draft...")
            application = self.apply(
                ApplyPlanRequest(plan=plan, output_path=request.output_path)
            )
            if progress_callback is not None:
                progress_callback("Đã tạo clone và áp dụng chỉnh sửa.")
        return TextSfxAgentResponse(
            analysis=analysis,
            decisions=decisions,
            context_decisions=context_decisions,
            plan=plan,
            application=application,
        )

    def prepare_agent_context(self, request: PlanRequest) -> AgentContext:
        self._require_model()
        return EditPlanner(
            self.settings.model_path, self.store, self.extractor, self.labeler, request.configuration
        ).prepare_agent_context(request.draft_path, request.style_id, request.instruction)

    def status(self) -> ModelStatus:
        model_path = self.settings.model_path.resolve()
        if not model_path.exists():
            return ModelStatus(ready=False, model_path=str(model_path))
        try:
            model = StyleTrainer.load_model(model_path)
        except (OSError, ValueError) as exc:
            return ModelStatus(
                ready=False,
                model_path=str(model_path),
                warnings=[str(exc)],
            )
        return ModelStatus(
            ready=True,
            model_path=str(model_path),
            model_fingerprint=model.get("model_fingerprint"),
            trained_drafts=int(model.get("trained_drafts", 0)),
            style_counts=model.get("style_counts", {}),
            created_at=model.get("created_at"),
            sfx_catalog_assets=int(
                (model.get("capcut_sfx_catalog") or {}).get("asset_count", 0)
            ),
            custom_sfx_assets=int(
                (model.get("custom_sfx_library") or {}).get("asset_count", 0)
            ),
            warnings=model.get("warnings", []),
        )

    def _require_model(self) -> Path:
        model_path = self.settings.model_path.resolve()
        if not model_path.exists():
            raise FileNotFoundError(
                f"No trained model found at {model_path}. Call POST /v1/train first."
            )
        return model_path
