from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(
        ..., min_length=1, max_length=8000, examples=["How do I check if a Python object is an instance of a class?"]
    )
