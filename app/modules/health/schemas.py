from pydantic import BaseModel


class AppHealth(BaseModel):
    status: str
    app: str


class DatabaseHealth(BaseModel):
    database: str
    version: str
    has_vector: bool
