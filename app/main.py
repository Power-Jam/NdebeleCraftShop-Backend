from fastapi import FastAPI

from app.controller import (
    UserController,
    ProductController,
    OrderController,
)

app = FastAPI(docs_url=None)

app.include_router(UserController.router)
app.include_router(ProductController.router)
app.include_router(OrderController.router)
