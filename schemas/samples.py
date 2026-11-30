"""The recorded sample runs a visitor can choose from (data/samples/index.json)."""

from typing import Annotated

from pydantic import BaseModel, Field, model_validator

import config

SampleId = Annotated[
    str, Field(pattern=config.SAMPLE_ID_PATTERN, max_length=config.SAMPLE_ID_MAX_CHARS)
]


class SampleCard(BaseModel):
    """What the start page shows for one sample: no run body."""

    id: SampleId
    title: str = Field(min_length=1, max_length=80)
    story: str = Field(min_length=1, max_length=200)  # one line
    client: str = Field(min_length=1, max_length=config.CLIENT_NAME_MAX_CHARS)
    country: str = Field(default="", max_length=60)
    verdict: str = Field(min_length=1, max_length=40)  # the recorded run's verdict label


class SampleEntry(SampleCard):
    file: str  # always "<id>.json", in data/samples

    @model_validator(mode="after")
    def file_is_named_for_the_id(self) -> "SampleEntry":
        if self.file != f"{self.id}.json":
            raise ValueError("a sample's file is named <id>.json")
        return self


class SamplesIndex(BaseModel):
    samples: Annotated[list[SampleEntry], Field(max_length=config.MAX_SAMPLES)] = []

    @model_validator(mode="after")
    def ids_are_unique(self) -> "SamplesIndex":
        ids = [s.id for s in self.samples]
        if len(ids) != len(set(ids)):
            raise ValueError("each sample id appears once")
        return self


class SamplesResponse(BaseModel):
    samples: list[SampleCard]
