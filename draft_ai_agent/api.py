from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from .agent_jobs import AgentJobs, capabilities
from .job_store import AgentJob, JobCreateRequest

from .material_catalog import (
    CatalogMaterial, MaterialCatalogView, MaterialImportRequest,
    MaterialImportResponse, MaterialReviewRequest, MaterialType,
)

from .schemas import (
    AgentContext,
    AgentDecisionBundle,
    AgentEditRequest,
    AgentEditResponse,
    AnalyzeDraftRequest,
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
)
from .service import DraftAIAgent
from .style_configuration import ClipConfiguration, ConfigureRequest, ConfirmationRequest, SaveProfileRequest
from .review_library import LearningRequest, PromptReviewRequest, ReviewScanRequest
from .schemas import StyleId
from .subtitle_models import CaptionStageRequest, CaptionImportRequest
from .caption_repair_models import RepairApplyRequest, RepairBindRequest, RepairCreateRequest, RepairImportRequest, RepairPrepareRequest
from .sentence_models import SentenceApplyRequest, SentenceCreateRequest, SentenceDecisionRequest


app = FastAPI(
    title="CapCut Draft AI Agent",
    version="3.6.0",
)
agent = DraftAIAgent()
jobs = AgentJobs(agent)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "engine": "chatgpt-skill-local-executor", "version": "3.6.0"}


@app.post("/v1/caption-sentence-jobs")
def create_sentence_subtitles(request: SentenceCreateRequest):
    return _execute(jobs.sentence_subtitles.create, request)


@app.post("/v1/jobs/{job_id}/caption-sentence/preview")
def preview_sentence_subtitles(job_id: str, request: SentenceDecisionRequest):
    return _execute(jobs.sentence_subtitles.preview, job_id, request)


@app.post("/v1/jobs/{job_id}/caption-sentence/apply")
def apply_sentence_subtitles(job_id: str, request: SentenceApplyRequest):
    return _execute(jobs.sentence_subtitles.apply, job_id, request)


@app.post("/v1/caption-repair-jobs")
def create_caption_repair(request: RepairCreateRequest):
    return _execute(jobs.caption_repair.create, request)


@app.post("/v1/jobs/{job_id}/caption-repair/prepare")
def prepare_caption_repair(job_id: str, request: RepairPrepareRequest):
    return _execute(jobs.caption_repair.prepare, job_id, request)


@app.post("/v1/jobs/{job_id}/caption-repair/bind")
def bind_caption_repair(job_id: str, request: RepairBindRequest):
    return _execute(jobs.caption_repair.bind, job_id, request)


@app.post("/v1/jobs/{job_id}/caption-repair/import")
def import_caption_repair(job_id: str, request: RepairImportRequest):
    return _execute(jobs.caption_repair.import_result, job_id, request)


@app.post("/v1/jobs/{job_id}/caption-repair/apply")
def apply_caption_repair(job_id: str, request: RepairApplyRequest):
    return _execute(jobs.caption_repair.apply, job_id, request)


class CaptionOnlyJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft: str = Field(min_length=1)
    output_path: str | None = None


@app.post("/v1/caption-jobs")
def create_caption_job(request: CaptionOnlyJobRequest):
    return _execute(jobs.create_caption_job, request.draft, request.output_path)


@app.get("/v1/jobs/{job_id}/captions")
def caption_request(job_id: str):
    return _execute(jobs.store.read_artifact, job_id, "caption_request.json")


@app.get("/v1/jobs/{job_id}/captions/plan")
def caption_plan(job_id: str):
    return _execute(jobs.store.read_artifact, job_id, "caption_plan.json")


@app.post("/v1/jobs/{job_id}/captions/bind")
def bind_captions(job_id: str):
    return _execute(jobs.captions.bind, job_id, None)


@app.post("/v1/jobs/{job_id}/captions/stage")
def stage_captions(job_id: str, request: CaptionStageRequest):
    return _execute(jobs.captions.stage, job_id, request)


@app.post("/v1/jobs/{job_id}/captions/import")
def import_captions(job_id: str, request: CaptionImportRequest):
    return _execute(jobs.captions.import_result, job_id, request)


@app.get("/v1/capabilities")
def agent_capabilities() -> dict:
    return capabilities()


@app.get("/v1/styles")
def trained_styles() -> dict:
    return {style.value: _execute(jobs.profiles.get, style) for style in StyleId}


@app.get("/v1/configuration/schema")
def configuration_schema():
    return ClipConfiguration.model_json_schema()


@app.get("/v1/profiles/{style}/history")
def profile_history(style: StyleId):
    return _execute(jobs.profiles.history, style)


@app.put("/v1/profiles/{style}")
def save_profile(style: StyleId, request: SaveProfileRequest):
    return _execute(jobs.profiles.save, style, request)


@app.put("/v1/jobs/{job_id}/configuration")
def configure_job(job_id: str, request: ConfigureRequest):
    return _execute(jobs.configure, job_id, request)


@app.post("/v1/jobs/{job_id}/confirm")
def confirm_job(job_id: str, request: ConfirmationRequest):
    return _execute(jobs.confirm, job_id, request)


@app.post("/v1/jobs/{job_id}/review")
def scan_job_review(job_id: str, request: ReviewScanRequest):
    return _execute(jobs.scan_review, job_id, request)


@app.post("/v1/jobs/{job_id}/prompt-before")
def begin_prompt_review(job_id: str, request: PromptReviewRequest):
    return _execute(jobs.prompt_before, job_id, request)


class PromptAfterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    snapshot_id: str
    draft_path: str | None = None


@app.post("/v1/jobs/{job_id}/prompt-after")
def finish_prompt_review(job_id: str, request: PromptAfterRequest):
    return _execute(jobs.prompt_after, job_id, request.snapshot_id, request.draft_path)


@app.get("/v1/reviews/{review_id}")
def get_review(review_id: str):
    return _execute(jobs.reviews.review, review_id)


@app.post("/v1/reviews/{review_id}/learn")
def learn_review(review_id: str, request: LearningRequest):
    return _execute(jobs.reviews.learn, review_id, request)


@app.get("/v1/library")
def get_experience_library():
    return _execute(jobs.reviews.lessons)


@app.post("/v1/library/{lesson_id}/retract")
def retract_lesson(lesson_id: str):
    return _execute(jobs.reviews.retract, lesson_id)


@app.post("/v1/jobs", response_model=AgentJob)
def create_job(request: JobCreateRequest) -> AgentJob:
    return _execute(jobs.create, request)


@app.get("/v1/jobs", response_model=list[AgentJob])
def list_jobs() -> list[AgentJob]:
    return _execute(jobs.store.list)


@app.get("/v1/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    return {"job": _execute(jobs.store.get, job_id), "events": _execute(jobs.store.events, job_id)}


@app.post("/v1/jobs/{job_id}/context", response_model=AgentJob)
def prepare_job(job_id: str) -> AgentJob:
    return _execute(jobs.context, job_id)


@app.get("/v1/jobs/{job_id}/artifacts/{name}")
def job_artifact(job_id: str, name: str) -> dict:
    return _execute(jobs.store.read_artifact, job_id, name)


@app.post("/v1/jobs/{job_id}/decisions", response_model=AgentJob)
def decide_job(job_id: str, request: AgentDecisionBundle) -> AgentJob:
    return _execute(jobs.decide, job_id, request)


@app.post("/v1/jobs/{job_id}/apply", response_model=AgentJob)
def apply_job(job_id: str) -> AgentJob:
    return _execute(jobs.apply, job_id)


class MaterialResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: MaterialType
    resource_ids: list[str] = Field(min_length=1, max_length=100)


@app.post("/v1/jobs/{job_id}/materials/resolve")
def resolve_job_materials(job_id: str, request: MaterialResolveRequest) -> dict:
    return _execute(jobs.resolve_materials, job_id, request.type, request.resource_ids)


@app.get("/v1/materials", response_model=MaterialCatalogView)
def list_materials(kind: MaterialType | None = None, query: str = "", limit: int = 100) -> MaterialCatalogView:
    return _execute(agent.list_materials, kind, query, limit)


@app.post("/v1/materials/import", response_model=MaterialImportResponse)
def import_materials(request: MaterialImportRequest) -> MaterialImportResponse:
    return _execute(agent.import_materials, request)


@app.post("/v1/materials/{kind}/{resource_id}/review", response_model=CatalogMaterial)
def review_material(kind: MaterialType, resource_id: str, request: MaterialReviewRequest) -> CatalogMaterial:
    return _execute(agent.review_material, kind, resource_id, request)


@app.post("/v1/agent/context", response_model=AgentContext)
def agent_context(request: PlanRequest) -> AgentContext:
    return _execute(agent.prepare_agent_context, request)


@app.get("/v1/model/status", response_model=ModelStatus)
def model_status() -> ModelStatus:
    return agent.status()


@app.post("/v1/dataset/build", response_model=DatasetBuildResponse)
def build_dataset(request: DatasetBuildRequest) -> DatasetBuildResponse:
    return _execute(agent.build_dataset, request)


@app.post("/v1/train", response_model=TrainResponse)
def train(request: TrainRequest) -> TrainResponse:
    return _execute(agent.train, request)


@app.post("/v1/sfx-catalog/scan", response_model=CapCutSfxCatalogScanResponse)
def scan_capcut_sfx_catalog(
    request: CapCutSfxCatalogScanRequest,
) -> CapCutSfxCatalogScanResponse:
    return _execute(agent.scan_capcut_sfx_catalog, request)


@app.post("/v1/custom-sfx/scan", response_model=CustomSfxLibraryScanResponse)
def scan_custom_sfx_library(
    request: CustomSfxLibraryScanRequest,
) -> CustomSfxLibraryScanResponse:
    return _execute(agent.scan_custom_sfx_library, request)


@app.post("/v1/drafts/analyze", response_model=DraftSummary)
def analyze_draft(request: AnalyzeDraftRequest) -> DraftSummary:
    return _execute(agent.analyze, request.draft_path)


@app.post("/v1/agent/plan", response_model=EditPlan)
def create_plan(request: PlanRequest) -> EditPlan:
    return _execute(agent.plan, request)


@app.post("/v1/agent/apply", response_model=ApplyPlanResponse)
def apply_plan(request: ApplyPlanRequest) -> ApplyPlanResponse:
    return _execute(agent.apply, request)


@app.post("/v1/agent/edit", response_model=AgentEditResponse)
def edit_draft(request: AgentEditRequest) -> AgentEditResponse:
    return _execute(agent.edit, request)


@app.post("/v1/agent/text-sfx", response_model=TextSfxAgentResponse)
def text_context_sfx(request: TextSfxAgentRequest) -> TextSfxAgentResponse:
    return _execute(agent.text_sfx, request)


def _execute(function, *args):
    try:
        return function(*args)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, RuntimeError, FileExistsError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def run() -> None:
    import uvicorn

    uvicorn.run("draft_ai_agent.api:app", host="127.0.0.1", port=30000, reload=False)


if __name__ == "__main__":
    run()
