"""Work templates over HTTP（GLOSSARY.md「工作」）: what the producer writes for themselves.

Reading at `/api/job-templates`; writing at `POST /api/job-templates`, one template naming
the characters it is for; throwing one away at `DELETE /api/job-templates/{id}`, which leaves
the jobs already scheduled as they were and keeps the template's jobs out of the weeks not
published yet (`job_templates`).
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from eidolon.assembly import Backend
from eidolon.job_list import SLOTS, Category
from eidolon.job_templates import MAX_NAME, MAX_NOTE, JobTemplateError
from eidolon.sessions import UserId


class TemplateInput(BaseModel):
    """A template to keep: what it is, and whom it is for."""

    name: str = Field(max_length=MAX_NAME)
    note: str = Field(max_length=MAX_NOTE)
    category: Category
    length: int = Field(ge=1, le=len(SLOTS))
    character_ids: list[str] = Field(min_length=1)


def add_job_template_routes(app: FastAPI, backend: Backend) -> None:
    templates = backend.job_templates

    @app.get("/api/job-templates")
    async def read(user_id: UserId) -> dict:
        """The producer's work templates, oldest first."""
        kept = await templates.read(user_id)
        return {"templates": [template.as_dict() for template in kept]}

    @app.post("/api/job-templates")
    async def save(user_id: UserId, template: TemplateInput) -> dict:
        """Keep a new template; its jobs join this week and the next once published."""
        try:
            kept = await templates.save(
                user_id, template.name, template.note, template.category, template.length,
                template.character_ids,
            )
        except JobTemplateError as e:
            raise HTTPException(400, str(e)) from None
        return kept.as_dict()

    @app.delete("/api/job-templates/{template_id}")
    async def delete(user_id: UserId, template_id: str) -> dict:
        """Throw a template away; what is already scheduled stays as it was."""
        if not await templates.delete(user_id, template_id):
            raise HTTPException(404, "没有这项工作模板")
        return {"deleted": True}
