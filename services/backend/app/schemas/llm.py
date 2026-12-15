from pydantic import BaseModel, Field, field_validator


class ScoreBreakdown(BaseModel):
    hook: int = Field(ge=0, le=100, description="Strength of the opening 3 seconds")
    emotion: int = Field(ge=0, le=100, description="Emotional resonance, tension, humor, or surprise")
    novelty: int = Field(ge=0, le=100, description="Contrarian insight, surprising claim, or unique angle")
    shareability: int = Field(ge=0, le=100, description="Likelihood viewers share/save/comment")
    completeness: int = Field(ge=0, le=100, description="Self-contained narrative arc with clear payoff")


class ViralClipCandidate(BaseModel):
    start: float = Field(ge=0.0, description="Start timestamp in seconds")
    end: float = Field(gt=0.0, description="End timestamp in seconds")
    title: str = Field(min_length=3, max_length=160)
    hook_text: str = Field(min_length=3, max_length=240)
    virality_score: int = Field(ge=0, le=100)
    score_breakdown: ScoreBreakdown
    reasoning: str = Field(min_length=10, max_length=1000)
    suggested_hashtags: list[str] = Field(default_factory=list, max_length=12)
    suggested_caption: str = Field(default="", max_length=500)

    @field_validator("end")
    @classmethod
    def end_after_start(cls, v: float, info) -> float:
        start = info.data.get("start", 0.0)
        if v <= start:
            raise ValueError("Clip end must be greater than start")
        return v

    @field_validator("suggested_hashtags")
    @classmethod
    def normalize_hashtags(cls, tags: list[str]) -> list[str]:
        cleaned: list[str] = []
        for t in tags:
            tag = t.strip().lstrip("#").replace(" ", "")
            if tag:
                cleaned.append(f"#{tag}")
        return cleaned[:10]


class ClipDetectionResponse(BaseModel):
    clips: list[ViralClipCandidate] = Field(default_factory=list)


class RegeneratedCopyResponse(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    hook_text: str = Field(min_length=3, max_length=240)
    suggested_hashtags: list[str] = Field(default_factory=list, max_length=12)
    suggested_caption: str = Field(default="", max_length=500)
