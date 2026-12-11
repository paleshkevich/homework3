from fastapi import FastAPI

app = FastAPI()


@app.get("/api/health")
def health():
    """Заглушка healthcheck: полная реализация выполняется отдельным шагом."""
    return {"status": "ok"}
