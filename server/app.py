from fastapi import FastAPI

app = FastAPI()

from fastapi import FastAPI

app = FastAPI(title="Stacked API")


@app.get("/")
def read_root():
    return {"message": "Stacked endpoint"}
