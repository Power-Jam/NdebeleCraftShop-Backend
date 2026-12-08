from fastapi import FastAPI

from app.controller import (
    UserController,
    ProductController,
    OrderController,
)

app = FastAPI()

app.include_router(UserController.router)
app.include_router(ProductController.router)
app.include_router(OrderController.router)