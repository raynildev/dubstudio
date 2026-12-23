from fastapi import FastAPI

from .handlers import health, system
from .studio import install

app = FastAPI(title="DubStudio", version="0.0.0")
app.get("/health")(health)
app.get("/api/system")(system)

install(app)
