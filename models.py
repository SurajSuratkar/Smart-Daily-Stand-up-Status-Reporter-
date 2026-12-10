"""Pydantic request and response models stored in MongoDB."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class Team(BaseModel):
    id: Optional[int] = None
    name: str = Field(min_length=1, max_length=120)
    lead_name: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = ConfigDict(from_attributes=True)


class Standup(BaseModel):
    id: Optional[int] = None
    team_id: int
    user_name: str = Field(min_length=1, max_length=120)
    yesterday: str = Field(min_length=1)
    today: str = Field(min_length=1)
    blockers: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = ConfigDict(from_attributes=True)
